"""Start or reuse this exact local project, then open the browser."""
from pathlib import Path
import argparse,hashlib,http.client,json,socket,threading,time,webbrowser
ROOT=Path(__file__).resolve().parent
IDENTITY=hashlib.sha256(str(ROOT).encode('utf-8')).hexdigest()[:16]
def status(port):
    connection=http.client.HTTPConnection('127.0.0.1',port,timeout=1)
    try:
        connection.request('GET','/api/status')
        response=connection.getresponse()
        return json.loads(response.read(10000)) if response.status==200 else {}
    except (OSError,ValueError):return {}
    finally:connection.close()
def choose_port(first):
    for port in range(first,first+20):
        if status(port).get('project_id')==IDENTITY:return port,True
        try:
            with socket.socket() as probe:probe.bind(('127.0.0.1',port))
            return port,False
        except OSError:continue
    raise RuntimeError('No free local port found')
def open_when_ready(port):
    for _ in range(100):
        if status(port).get('project_id')==IDENTITY:
            webbrowser.open(f'http://127.0.0.1:{port}/');return
        time.sleep(.2)
if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--port',type=int,default=8765);args=parser.parse_args()
    port,running=choose_port(args.port)
    if running:webbrowser.open(f'http://127.0.0.1:{port}/')
    else:
        import uvicorn,os
        os.chdir(ROOT)
        threading.Thread(target=open_when_ready,args=(port,),daemon=True).start()
        uvicorn.run('app:app',host='127.0.0.1',port=port)
