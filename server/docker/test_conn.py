import socket
try:
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(2)
    s.connect(('192.168.0.50', 502))
    print('¡Conexion Python exitosa!')
    s.close()
except Exception as e:
    print('Error:', e)
