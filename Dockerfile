FROM python:3.12-slim
WORKDIR /app
COPY linecheck.py server.py index.html ./
COPY samples/ ./samples/
RUN useradd --system --uid 10001 inspector && mkdir /data && chown inspector /data
USER inspector
EXPOSE 8080
HEALTHCHECK --interval=10s --timeout=3s CMD ["python","-c","import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/api/report',timeout=2)"]
CMD ["python","server.py","--demo","--host","0.0.0.0","--db","/data/linecheck.db"]
