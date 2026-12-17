"""Start the container API on the port assigned by the hosting platform."""
import os
import uvicorn

if __name__=='__main__':
 uvicorn.run('engine.hosted:app',host='0.0.0.0',port=int(os.environ.get('PORT','80')))
