# -*- coding: utf-8 -*-
"""Transport only. Owners check their session and request tokens on delivery."""
import json


def post(url, key, body, callback, timeout=4.0, compressed=False):
    import BigWorld
    mime = 'application/x-ctm-zlib-base64' if compressed else 'application/json'
    headers = [('Authorization','Bearer '+str(key)),('Content-Type',mime)]
    BigWorld.fetchURL(str(url),callback,headers,timeout,'POST',body)


def roster(base, key, query, done, timeout=4.0, limit=4194304):
    def receive(response):
        try:
            if response.responseCode!=200 or len(response.body)>limit:
                raise ValueError('response')
            data = json.loads(response.body)
            if not isinstance(data,dict) or not all(isinstance(v,dict) and 'version' in v and 'revision' in v for v in data.itervalues()):
                raise ValueError('roster')
        except Exception:
            data = None
        done(data)
    try:
        post(base+'/v1/roster',key,json.dumps(query,separators=(',',':')),receive,timeout)
    except Exception:
        done(None)
