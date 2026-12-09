from __future__ import annotations

import os

from flask import Flask, jsonify

import ga4
from ranking import RankingService, load_sites

BASE = os.path.dirname(os.path.abspath(__file__))


def create_app(service: RankingService = None) -> Flask:
    app = Flask(__name__)
    app.json.ensure_ascii = False
    svc = service or RankingService(load_sites(os.path.join(BASE, "sites.json")), ga4.fetch_rows)

    @app.get("/ranking/<key>.json")
    def ranking(key):
        status, body, headers = svc.get(key)
        resp = jsonify(body)
        resp.status_code = status
        for k, v in headers.items():
            resp.headers[k] = v
        resp.headers["Access-Control-Allow-Origin"] = "*"
        return resp

    @app.get("/healthz")
    def healthz():
        return "ok"

    return app


app = create_app()
