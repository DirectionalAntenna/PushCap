import os
import ssl
import threading
import asyncio
from flask import Flask, request, send_from_directory
from tornado.wsgi import WSGIContainer
from tornado.httpserver import HTTPServer
from tornado.ioloop import IOLoop

app = Flask(__name__)
UPLOAD_DIR = os.path.join(os.path.dirname(__file__), 'uploads')
playlist_counters = {}
counter_lock = threading.Lock()

@app.route('/http_upload_hls', methods=['PUT'])
def hls_ingest():
    try:
        stream_key = request.args.get('cid')
        file_name = request.args.get('file')

        if not stream_key or not file_name:
            return '스트림 ID나 FILE 이름이 없음.', 400

        stream_dir = os.path.join(UPLOAD_DIR, stream_key)
        os.makedirs(stream_dir, exist_ok=True)
        file_path = os.path.join(stream_dir, file_name)

        request_body = request.environ['wsgi.input'].read()

        with open(file_path, 'wb') as f:
            f.write(request_body)

        file_size = len(request_body)
        if file_size == 0:
            print(f'Warning: 0-byte file: {stream_key}/{file_name}')
        else:
            print(f'저장: {stream_key}/{file_name} ({file_size} bytes)')

        if file_name.endswith('.m3u8'):
            with counter_lock:
                playlist_counters.setdefault(stream_key, {})
                current_counter = playlist_counters[stream_key].get(file_name, 0)
                playlist_counters[stream_key][file_name] = current_counter + 1

            base_name, extension = os.path.splitext(file_name)
            new_file_name = f'{base_name}.{current_counter}{extension}'
            new_file_path = os.path.join(stream_dir, new_file_name)

            with open(new_file_path, 'wb') as f:
                f.write(request_body)

            print(f'-&gt; M3U8 순차 저장 : {stream_key}/{new_file_name}')

        return 'OK', 200

    except Exception as e:
        print(f"HLS 입수 오류: {e}")
        return 'Internal Server Error', 500

@app.route('/streams/&lt;string:stream_key&gt;/&lt;string:file_name&gt;', methods=['GET'])
def hls_playback(stream_key, file_name):
    stream_dir = os.path.join(UPLOAD_DIR, stream_key)
    return send_from_directory(stream_dir, file_name)

if __name__ == '__main__':
    async def main():
        ssl_ctx = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH)
        ssl_ctx.load_cert_chain(certfile='cert.pem', keyfile='key.pem')

        http_server = HTTPServer(
            WSGIContainer(app),
            ssl_options=ssl_ctx
        )
        http_server.listen(443, address='0.0.0.0')
        print("Starting PushCap HTTPS server on port 443...")
        print("스트림을 쏘세요!")
        await asyncio.Event().wait()

    asyncio.run(main())
