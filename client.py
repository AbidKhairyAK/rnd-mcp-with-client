import subprocess
import json
import time
import ollama 

# --- 1. Konfigurasi Ollama dan Klien API ---

OLLAMA_MODEL_NAME = "hf.co/bartowski/Llama-3.2-1B-Instruct-GGUF" # Pastikan model ini sudah ditarik di Ollama
# Inisialisasi klien Ollama
# Sesuaikan host jika Ollama berjalan di tempat lain (misalnya di Docker)
client = ollama.Client(host='http://localhost:11434') 
print(f"Using Ollama model via SDK: {OLLAMA_MODEL_NAME}")

# Penghitung ID untuk pesan JSON-RPC
id_counter = 0

# --- 2. Menjalankan Server MCP sebagai Sub-process ---

print("\nStarting MCP server (server.py)...")

# Menggunakan Popen untuk interaksi melalui stdin/stdout
server = subprocess.Popen(
    ['python3', 'server.py'],  # Ganti 'python3' dengan 'python' jika diperlukan
    stdout=subprocess.PIPE,
    stderr=subprocess.PIPE,
    stdin=subprocess.PIPE,
    text=True,  # Input/output diperlakukan sebagai string teks
)

time.sleep(1) # Beri waktu sebentar agar server siap

try:
    # Coba baca baris output pertama dari server untuk verifikasi
    server_init_line = server.stdout.readline().strip() 
    print(f"Server output check: {server_init_line}")
except:
    print("Could not read server initial output.")

print("MCP server running as subprocess.")

# --- 3. Fungsi Utilitas JSON-RPC ---

def create_message(method_name, params, id_val=None):
    """Membuat pesan JSON-RPC 2.0."""
    message = {
        "jsonrpc": "2.0",
        "method": method_name,
        "params": params,
    }
    if id_val is not None:
        message["id"] = id_val
    return json.dumps(message)

def send_message(message):
    """Mengirim pesan ke server melalui stdin."""
    server.stdin.write(message + "\n")
    server.stdin.flush()

def receive_message():
    """Membaca dan memparsing respons JSON-RPC dari server."""
    try:
        server_output_line = server.stdout.readline() 
        server_output = json.loads(server_output_line)
        
        if "result" in server_output:
            return server_output["result"]
        elif "error" in server_output:
            return f"Error: {server_output['error']}"
        else:
            return server_output 
    except json.JSONDecodeError:
        return f"Error: Invalid JSON response: {server_output_line.strip()}"
    except Exception as e:
        return f"An error occurred while receiving message: {e}"

# --- 4. Inisialisasi Komunikasi MCP ---

print("\n--- Starting MCP Initialization ---")

id_counter += 1
init_message = create_message(
    "initialize",
    {
        "clientInfo": {
            "name": "Llama Agent",
            "version": "0.1"
        },
        "protocolVersion": "2024-11-05",
        "capabilities": {},
    },
    id_val=id_counter
)

send_message(init_message)
response = receive_message()

if isinstance(response, dict) and "serverInfo" in response:
    server_name = response["serverInfo"]["name"]
    print(f"Initializing {server_name}...")
else:
    server_name = "Unknown Server"
    print(f"Initialization response error: {response}")

init_complete_message = create_message("notifications/initialized", {})
send_message(init_complete_message)
print("Initialization complete. Communication established.")

# --- 5. Mendapatkan Daftar Alat dari Server ---

id_counter += 1
print("\n--- Listing Tools ---")

list_tools_message = create_message("tools/list", {}, id_val=id_counter)
send_message(list_tools_message)
response = receive_message()

server_tools = []
if isinstance(response, dict) and "tools" in response:
    server_tools = response["tools"]
    print(f"Found {len(server_tools)} tools:")
    for tool in server_tools:
        print(f"  Tool Name: {tool['name']}")
        
else:
    print(f"Error listing tools: {response}")

# --- 6. Mengonversi Alat ke Format Panggilan Fungsi untuk Ollama SDK ---

available_functions = {} # Kamus untuk lookup
tool_schema_list = []    # List untuk SDK Ollama

for tool in server_tools:
    func_name = tool["name"]
    available_functions[func_name] = tool 

    # Format JSON Schema untuk Ollama SDK
    tool_schema = {
        "type": "function",
        "function": {
            "name": func_name,
            "description": tool["description"],
            "parameters": {
                "type": "object",
                "properties": tool["inputSchema"]["properties"],
                "required": tool["inputSchema"].get("required", []), 
            },
        }
    }
    tool_schema_list.append(tool_schema)
    
print(f"Tools prepared for Ollama SDK ({len(tool_schema_list)} tools).")

# --- 7. Melakukan Inferensi dan Panggilan Alat dengan Ollama SDK ---

print("\n--- Performing LLM Inference (Ollama SDK) ---")
prompt = "Write 'hello mcp' into a file named 'test.txt' and then list the contents of the current directory."
print(f"User Prompt: {prompt}")

messages = [
    {"role": "system", "content": "You are a helpful assistant. Use the provided tools when necessary."},
    {"role": "user", "content": prompt},
]

try:
    # Panggil Ollama menggunakan SDK
    response = client.chat(
        model=OLLAMA_MODEL_NAME,
        messages=messages,
        tools=tool_schema_list
    )
except Exception as e:
    print(f"Error during Ollama chat call. Is Ollama running?: {e}")
    response = None

llm_message = response['message'] if response else None

if llm_message and 'tool_calls' in llm_message and llm_message['tool_calls']:
    
    # Ambil panggilan alat pertama (LLM mungkin membuat beberapa, tapi kita proses satu per satu)
    tool_call = llm_message['tool_calls'][0] 
    function_name = tool_call['function']['name']
    arguments = tool_call['function']['arguments']
    
    print(f"\nLLM decided to call function: {function_name}")
    print(f"With parameters: {arguments}")
    
    # 7.3. Membuat dan Mengirim Pesan MCP tools/call
    id_counter += 1 
    function_call_message = create_message("tools/call", {
        "name": function_name,
        "arguments": arguments,
    }, id_val=id_counter)
    
    send_message(function_call_message)
    
    # 7.4. Menerima Hasil dari MCP Server
    mcp_response = receive_message() 
    
    if isinstance(mcp_response, dict) and 'content' in mcp_response and mcp_response['content']:
        tool_result = mcp_response["content"][0]["text"]
        print(f"\nTool Execution Result from MCP Server:")
        print("="*20)
        print(tool_result.strip())
        print("="*20)

        # (Untuk tutorial lanjutan: Anda akan mengirim hasil ini kembali ke LLM)
        
    else:
        print(f"Error or unexpected format from MCP server response: {mcp_response}")

elif llm_message and 'content' in llm_message:
    # Ini adalah respons teks biasa
    print(f"\nLLM response (plain text): {llm_message['content']}")

else:
    print("No valid function call or content received.")

# --- Mematikan subprocess server ---
if 'server' in globals() and server:
    # Coba baca stderr untuk melihat log error server (opsional)
    # stderr_output = server.stderr.read()
    # if stderr_output:
    #     print(f"\nServer STDERR:\n{stderr_output}")

    server.terminate()
    server.wait()
    print("\nMCP Server terminated.")