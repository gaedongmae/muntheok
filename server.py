#!/usr/bin/env python3
"""「문턱」 프로토타입 정적 서버 (개발용).

    python3 server.py            → http://127.0.0.1:8080
    PORT=9000 python3 server.py

빌드 산출물 web/ 만 정적으로 서빙한다. API 키는 서버(BFF) 밖으로 나가지 않는다:
이 프로토타입에서는 생성된 정적 HTML/JSON 에만 데이터가 들어가고 브라우저는 GenRank를 직접 부르지 않는다.
"""
import functools
import http.server
import os
import socketserver

HERE = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(HERE, "web")
PORT = int(os.environ.get("PORT", "8080"))


class Handler(http.server.SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header("Cache-Control", "no-cache")
        self.send_header("X-Content-Type-Options", "nosniff")
        super().end_headers()

    def log_message(self, fmt, *args):
        print("[muntheok]", fmt % args)


def main():
    socketserver.TCPServer.allow_reuse_address = True
    with socketserver.TCPServer(("127.0.0.1", PORT), functools.partial(Handler, directory=WEB)) as httpd:
        print(f"문턱 프로토타입: http://127.0.0.1:{PORT}/  (web/ 폴더 매핑, Ctrl+C 종료)")
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
