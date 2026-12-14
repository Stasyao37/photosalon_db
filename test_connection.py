import pyodbc
from getpass import getpass

pyodbc.pooling = False

token = getpass("Введите токен сотрудника: ")

prefix, employee_id, secret = token.strip().split("-", 2)

username = f"ps_emp_{employee_id}"

connection_string = (
    "DRIVER={ODBC Driver 18 for SQL Server};"
    "SERVER=192.168.122.1,1433;"
    "DATABASE=Kapitonov_SR;"
    f"UID={username};"DB_USER=
DB_PASSWORD=
    f"PWD={secret};"
    "Encrypt=yes;"
    "TrustServerCertificate=yes;"
)

connection = pyodbc.connect(
    connection_string,
    autocommit=True,
    timeout=5
)

try:
    cursor = connection.cursor()

    cursor.execute("EXEC dbo.sp_Текущий_Сотрудник")

    print("Подключение успешно!")
    print(cursor.fetchone())

finally:
    connection.close()