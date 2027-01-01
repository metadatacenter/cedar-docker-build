"""Check actual nginx responses in an unprivileged modern frontend image."""
from pathlib import Path
import re
import subprocess
import sys
import tempfile

APPS = {'workspace':('cedar-workspace/app',4201), 'template-designer':('cedar-template-designer/app',4202),
        'openview':('cedar-openview-dist',4220), 'monitoring':('cedar-monitoring-dist',4300),
        'bridging':('cedar-bridging-dist',4340), 'content':('cedar-content-distribution',4240)}
# The applications whose pages load the editor from node_modules, which npm leaves out of their package.
EDITOR_APPS = ('openview', 'bridging')
EDITOR = 'node_modules/cedar-embeddable-editor/cedar-embeddable-editor.host-fonts.js'


def verify(image):
    app=image.rsplit('/',1)[-1].split(':',1)[0].removeprefix('cedar-frontend-')
    root,port=APPS[app]
    container=subprocess.check_output(['docker','create','--entrypoint','nginx',image,'-g','daemon off;'],text=True).strip()
    try:
        with tempfile.TemporaryDirectory() as directory:
            probes={'mjs':('export const ready = true;','application/javascript'),
                    'js':('window.ready=true;','application/javascript'),
                    'css':('body { color: black; }','text/css'), 'html':('<p>ready</p>','text/html')}
            for extension,(body,_) in probes.items():
                path=Path(directory)/('cedar-mime-probe.'+extension);path.write_text(body)
                subprocess.run(['docker','cp',str(path),f'{container}:/srv/cedar/{root}/{path.name}'],check=True)
            subprocess.run(['docker','start',container],check=True)
            def request(path):
                return subprocess.check_output(['docker','exec',container,'curl','--silent','--show-error',
                    '--retry','20','--retry-connrefused','--retry-delay','1','--max-time','5',
                    '--dump-header','-',f'http://127.0.0.1:{port}/{path}'],text=True,timeout=40)
            for extension,(body,mime) in probes.items():
                response=request('cedar-mime-probe.'+extension)
                headers,content=response.split('\n\n',1)
                assert re.search(r'^HTTP/\S+ 200 ',headers), headers
                assert re.search(r'^Content-Type: '+re.escape(mime)+r'(?:;[^\r\n]*)?$',headers,re.M|re.I), headers
                assert content==body, 'Static payload bytes changed'
            missing=request('cedar-mime-missing.mjs').split('\n',1)[0]
            assert ' 404 ' in missing, 'Missing module fell back to HTML: '+missing
            if app in EDITOR_APPS:
                # A missing file falls back to the page's HTML with a 200, so the type is what tells.
                headers,content=request(EDITOR).split('\n\n',1)
                assert re.search(r'^HTTP/\S+ 200 ',headers), headers
                assert re.search(r'^Content-Type: application/javascript(?:;[^\r\n]*)?$',headers,re.M|re.I), \
                    'The image does not carry the editor its page loads: '+headers
                assert 'cedar-embeddable-editor' in content, 'The editor script defines no editor'
            hashed=Path(directory)/'cedar-cache-probe-ABCD2345.js'
            hashed.write_text('window.hashed=true;')
            subprocess.run(['docker','cp',str(hashed),f'{container}:/srv/cedar/{root}/{hashed.name}'],check=True)
            hashed_headers,hashed_body=request(hashed.name).split('\n\n',1)
            assert re.search(r'^HTTP/\S+ 200 ',hashed_headers), hashed_headers
            assert re.search(r'^Cache-Control:.*immutable',hashed_headers,re.M|re.I), hashed_headers
            assert hashed_body=='window.hashed=true;'
            missing_hashed=request('main-CACHESMK.js').split('\n\n',1)[0]
            assert re.search(r'^HTTP/\S+ 404 ',missing_hashed), 'Missing hashed bundle fell back to HTML: '+missing_hashed
            assert not re.search(r'^Cache-Control:.*immutable',missing_hashed,re.M|re.I), missing_hashed
        print('Verified JavaScript module MIME, hashed bundle caching, and missing-asset 404: '+image)
    finally:
        subprocess.run(['docker','rm','--force','--volumes',container],check=True)


if __name__=='__main__':verify(sys.argv[1])
