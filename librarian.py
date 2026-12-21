from app import connect
db=connect()
name=input('Registered username: ').strip()
print('Updated:',db.execute("UPDATE users SET role='admin' WHERE name=?",(name,)).rowcount)
db.close()
