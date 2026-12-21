import tempfile,os,concurrent.futures
os.environ.pop("DATABASE_URL",None)
if os.getenv("GITHUB_ACTIONS")=="true" and os.getenv("CI_TEST_DATABASE"):
    os.environ["DATABASE_URL"]=os.environ["CI_TEST_DATABASE"]
test=tempfile.TemporaryDirectory()
os.environ['LIBRARY_DATA']=test.name
from app import app,connect
app.testing=True
a,b=app.test_client(),app.test_client()
def post(c,url,**args):
    with c.session_transaction() as s: args['csrf']=s['token']
    return c.post(url,data=args,follow_redirects=True)
for c,name in [(a,'testA'),(b,'testB')]:
    assert c.get('/').status_code==200
    assert post(c,'/account/register',name=name,password='demo-test').status_code==200
db=connect()
assert a.post('/loan/borrow/1').status_code==400
assert a.get('/?q=余华').text.count('<article>')==1
assert post(a,'/book').status_code==403
with concurrent.futures.ThreadPoolExecutor(2) as pool:
    responses=list(pool.map(lambda c:post(c,'/loan/borrow/4').text,[a,b]))
assert sum('借阅成功' in x for x in responses)==1
owner,other=(a,b) if '借阅成功' in responses[0] else (b,a)
assert post(other,'/loan/return/1').status_code==404
assert '已续借' in post(owner,'/loan/renew/1').text
assert post(owner,'/loan/renew/1').status_code==400
assert '已归还' in post(owner,'/loan/return/1').text
assert '借阅成功' in post(other,'/loan/borrow/4').text
assert '已在你的借阅中' in post(other,'/loan/borrow/4').text
for i in [1,2,3,5]:assert '借阅成功' in post(other,'/loan/borrow/'+str(i)).text
assert '已借满' in post(other,'/loan/borrow/6').text
db.execute("UPDATE users SET role='admin' WHERE name='testA'")
assert '已入库' in post(a,'/book',title='测试书目',author='测试作者',topic='文学',count=3).text
post(a,'/account/out')
assert '用户名或密码错误' in post(a,'/account/login',name='testA',password='bad-password').text
assert '新书入库' in post(a,'/account/login',name='testA',password='demo-test').text
db.close()
print('PASS: registration, search, role, CSRF, simultaneous borrow, ownership, renewal, return, duplicates, limit, catalog, login')
