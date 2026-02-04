from mcp.server.fastmcp import FastMCP
import os

# Inisialisasi server MCP
# Memberi nama "Local Agent Helper"
server = FastMCP("Local Agent Helper")

# --- Definisi Alat (Tools) ---

@server.tool()
def ls(directory: str) -> str:
    "List the contents of a directory."
    # Menggunakan os.listdir untuk mendapatkan daftar file/folder
    try:
        return "\n".join(os.listdir(directory))
    except Exception as e:
        return f"Error: {e}"
        
@server.tool()
def cat(file: str) -> str:
    "Read the contents of a file."
    # Membaca konten file
    try:
        with open(file, "r") as f:
            return f.read()
    except Exception as e:
        # Mengembalikan string kosong jika terjadi error (misal: file tidak ditemukan)
        return f"Error: {e}"
        
@server.tool()
def echo(message: str, file: str) -> str:
    "Write text to a file."
    # Menulis teks ke file
    try:
        with open(file, "w") as f:
            f.write(message)
            return "success"
    except Exception as e:
        return f"failed: {e}"

if __name__ == "__main__":
    print("Server definitions complete. Ready to run.")
    try:
        server.run() # Baris PENTING untuk menjalankan FastMCP dan mendengarkan stdin/stdout
    except Exception as e:
        pass 