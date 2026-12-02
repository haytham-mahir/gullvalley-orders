"""Gull Valley orders sync (runs every 5 minutes in GitHub Actions).

Pulls submissions from the Jotform order form(s), and for every order that is new or
was edited since the last run, encrypts it to the portal's PUBLIC key and writes a new
chunk file. Orders are never removed, so deleting them in Jotform later is safe.

Secrets (GitHub > Settings > Secrets and variables > Actions):
  JOTFORM_KEY_NEW  API key of the Jotform account that owns form 263346774852266
  JOTFORM_KEY_OLD  API key of the Jotform account that owns form 250756355108256
"""
import base64, gzip, hashlib, html, json, os, re, sys, time, urllib.parse, urllib.request
from datetime import datetime, timedelta, timezone

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

FORMS = [  # (label, secret name, form id)
    ('new', 'JOTFORM_KEY_NEW', '263346774852266'),
    ('old', 'JOTFORM_KEY_OLD', '250756355108256'),
]
API = 'https://api.jotform.com'
LOOKBACK_DAYS = 60  # after the first full pull, only recent orders are re-checked
# Test submissions made while setting up the form (never imported)
SKIP_IDS = {'6719779297016980825', '6719884318397800122', '6719886428397442931', '6719888518392159324'}

B64 = lambda b: base64.b64encode(b).decode()


def api(path, key, **params):
    params['apiKey'] = key
    url = f'{API}{path}?{urllib.parse.urlencode(params)}'
    for attempt in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'gullvalley-sync'}), timeout=60) as r:
                data = json.load(r)
            if data.get('responseCode') != 200:
                raise RuntimeError(f"Jotform error {data.get('responseCode')}: {data.get('message')}")
            return data
        except Exception as e:
            if attempt == 2:
                raise
            time.sleep(3 * (attempt + 1))


def encrypt_chunk(pub_b64, obj):
    pub = serialization.load_der_public_key(base64.b64decode(pub_b64))
    eph = ec.generate_private_key(ec.SECP256R1())
    key = HKDF(hashes.SHA256(), 32, b'gv-orders-v2', b'chunk').derive(eph.exchange(ec.ECDH(), pub))
    iv = os.urandom(12)
    ct = AESGCM(key).encrypt(iv, gzip.compress(json.dumps(obj, separators=(',', ':')).encode(), 9), b'gullvalley-orders-v2')
    epk = eph.public_key().public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
    return {'v': 2, 'epk': B64(epk), 'iv': B64(iv), 'ct': B64(ct)}


# ---------------- normalisation (same shape as the portal expects) ----------------
GROUPS = [
    ('Tomatoes', re.compile(r'tomat|gustomato', re.I)),
    ('Sauces & Preserves', re.compile(r'sauce|bruschetta|ketchup|pickle|pesto|marinara|arrabiata', re.I)),
    ('Lettuce & Greens', re.compile(r'lettuce|kale|bok choy|romaine|oak leaf|butterhead|green onion', re.I)),
    ('Herbs', re.compile(r'basil|mint', re.I)),
    ('Cucumbers', re.compile(r'cucumber', re.I)),
    ('Beans', re.compile(r'bean', re.I)),
]
group_of = lambda n: next((g for g, rx in GROUPS if rx.search(n)), 'Other')


def clean(s):
    return re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', s or ''))).strip()


def num(s):
    m = re.search(r'\d+(?:\.\d+)?', (s or '').replace(',', '.'))
    return float(m.group()) if m else None


def normalise(sub, questions, label):
    ans = sub.get('answers') or {}
    A = {a.get('name'): a for a in ans.values() if a.get('name')}
    v = lambda n: (A.get(n) or {}).get('answer')
    bn = v('businessName') if isinstance(v('businessName'), dict) else {}
    biz = next((bn[k] for k in ('city', 'addr_line1', 'addr_line2', 'state', 'postal') if bn.get(k)), '')
    fn = v('name') if isinstance(v('name'), dict) else {}
    person = ' '.join(x for x in [fn.get('first', ''), fn.get('last', '')] if x).strip()
    kind = v('typeA') or ''
    loc = v('whereWould') or ''
    slot = ''
    items = []
    for qid, a in ans.items():
        t = a.get('type')
        if t == 'control_appointment' and isinstance(a.get('answer'), dict) and a['answer'].get('date'):
            slot = a['answer']['date']
        if t != 'control_matrix' or not isinstance(a.get('answer'), dict):
            continue
        cols = [clean(c) for c in ((questions.get(qid) or {}).get('mcolumns') or '').split('|')]
        for row, cell in a['answer'].items():
            vals = cell
            if isinstance(cell, str):
                try:
                    vals = json.loads(cell)
                except Exception:
                    vals = [cell]
            if not isinstance(vals, list):
                vals = [vals]
            for i, raw in enumerate(vals):
                if str(raw).strip() == '':
                    continue
                p = clean(row)
                items.append({'p': p, 'g': group_of(p), 'u': cols[i] if i < len(cols) and cols[i] else 'Qty', 'q': num(str(raw)), 'r': str(raw).strip()})
    dt = v('deliveryOr') if isinstance(v('deliveryOr'), dict) else {}
    tm = v('deliveryOr153') if isinstance(v('deliveryOr153'), dict) else {}
    ph = v('phoneNumber')
    return {
        'id': sub['id'], 'form': label, 'created': sub.get('created_at', ''), 'updated': sub.get('updated_at') or '',
        'kind': 'Business' if 'Business' in kind else ('Individual' if kind else ''),
        'customer': (biz or person).strip(), 'contact': person if biz else '',
        'phone': ph.get('full', '') if isinstance(ph, dict) else (ph or ''), 'email': v('email') or '',
        'location': loc, 'locationOther': (v('otherplease') or '') if loc == 'Other' else '',
        'pickupDate': (dt.get('datetime') or '')[:10],
        'pickupTime': f"{tm.get('hourSelect')}:{tm.get('minuteSelect') or '00'} {tm.get('ampm') or ''}".strip() if tm.get('hourSelect') else '',
        'slot': slot,
        'checked': (v('checkWhatever') or []) + (v('checkWhatever83') or []) + (v('saucesAnd') or []),
        'notes': v('weKnow') or '', 'items': items,
    }


def main():
    keys = json.load(open('keys.json'))
    manifest = json.load(open('manifest.json'))
    os.makedirs('data', exist_ok=True)
    seen_path = 'data/seen.json'
    seen = json.load(open(seen_path)) if os.path.exists(seen_path) else {}
    changed, ran = [], 0
    for label, env, form_id in FORMS:
        key = os.environ.get(env, '').strip()
        if not key:
            print(f'[{label}] no {env} secret set - skipping')
            continue
        ran += 1
        first = not any(k.startswith(form_id[-6:] + ':') for k in seen)
        questions = None  # fetched only if something new turns up (saves API calls)
        params = {'limit': 1000, 'orderby': 'created_at'}
        if not first:
            since = (datetime.now(timezone.utc) - timedelta(days=LOOKBACK_DAYS)).strftime('%Y-%m-%d %H:%M:%S')
            params['filter'] = json.dumps({'created_at:gt': since})
        subs, offset = [], 0
        while True:
            page = api(f'/form/{form_id}/submissions', key, offset=offset, **params)['content'] or []
            subs += page
            if len(page) < params['limit']:
                break
            offset += params['limit']
        n_new = 0
        for s in subs:
            sid = form_id[-6:] + ':' + hashlib.sha256(f"{form_id}:{s['id']}".encode()).hexdigest()[:16]
            ver = hashlib.sha256(f"{s.get('updated_at') or ''}|{s.get('created_at')}".encode()).hexdigest()[:12]
            if seen.get(sid) == ver or s['id'] in SKIP_IDS:
                continue
            if sid not in seen and s.get('status') != 'ACTIVE':
                continue  # never import something already deleted before we saw it
            if questions is None:
                questions = api(f'/form/{form_id}/questions', key)['content'] or {}
            changed.append(normalise(s, questions, label))
            seen[sid] = ver
            n_new += 1
        print(f'[{label}] checked {len(subs)} submissions, {n_new} new/updated')
    if not ran:
        print('No Jotform API keys configured yet.')
        return
    if changed:
        now = datetime.now(timezone.utc)
        name = f"data/c{now.strftime('%Y%m%d%H%M%S')}-{os.urandom(3).hex()}.json"
        json.dump(encrypt_chunk(keys['pub'], {'orders': changed}), open(name, 'w'))
        manifest['chunks'].append(name)
        manifest['updatedAt'] = now.isoformat()
        json.dump(manifest, open('manifest.json', 'w'), indent=1)
        json.dump(seen, open(seen_path, 'w'), separators=(',', ':'))
        print(f'Wrote {name} with {len(changed)} orders')
    else:
        print('Nothing new.')


if __name__ == '__main__':
    main()
