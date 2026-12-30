"""Hourly Blizzard auction pull for WoW Forever, run by GitHub Actions.
Reads BLIZZARD_CLIENT_ID and BLIZZARD_CLIENT_SECRET from the environment (the repo's Actions secrets), downloads one
auction house's listings (house reply plus its commodities), and writes the same per-item summary that WoW Sync writes:
  out/h<house>_<yyyy-MM-dd_HHmm>Z.csv   with '# house=.. snapshot=..' then itemId,min,median,quantity,listings (copper)
Never prints the secret or the token. Standard library only."""
import base64, csv, datetime, email.utils, io, json, os, sys, urllib.parse, urllib.request

REGION = os.environ.get('REGION', 'us')
RULESET = int(os.environ.get('RULESET', '3'))
HOUSE = int(os.environ.get('HOUSE', '119'))
API = 'https://%s.api.blizzard.com' % REGION
NS = 'dynamic-forever-%s' % REGION

def token():
    cid, sec = os.environ.get('BLIZZARD_CLIENT_ID', '').strip(), os.environ.get('BLIZZARD_CLIENT_SECRET', '').strip()
    missing = [n for n, v in (('BLIZZARD_CLIENT_ID', cid), ('BLIZZARD_CLIENT_SECRET', sec)) if not v]
    if missing: sys.exit('Missing in the repo secrets: ' + ', '.join(missing) + ' (name must match exactly).')
    req = urllib.request.Request('https://oauth.battle.net/token', data=b'grant_type=client_credentials', method='POST',
                                 headers={'Authorization': 'Basic ' + base64.b64encode(('%s:%s' % (cid, sec)).encode()).decode(),
                                          'Content-Type': 'application/x-www-form-urlencoded'})
    try:
        with urllib.request.urlopen(req, timeout=60) as r: return json.load(r)['access_token']
    except urllib.error.HTTPError as e:
        sys.exit('Blizzard turned down the token request (HTTP %d). Check the two secrets.' % e.code)

def get(url, tok):
    u = urllib.parse.urlparse(url)
    if u.scheme != 'https' or u.hostname != '%s.api.blizzard.com' % REGION: raise ValueError('not a Blizzard API address')
    if 'namespace=' not in url: url += ('&' if '?' in url else '?') + 'namespace=%s&locale=en_US' % NS
    req = urllib.request.Request(url, headers={'Authorization': 'Bearer ' + tok})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.load(r), r.headers.get('Last-Modified')

def summarize(auctions):
    by = {}
    for a in auctions:
        if not isinstance(a, dict) or not isinstance(a.get('item'), dict) or not a['item'].get('id'): continue
        q = int(a.get('quantity') or 1)
        u = a.get('unit_price')
        if u: u = float(u)
        elif a.get('buyout'): u = float(a['buyout']) / q
        else: continue   # bid-only
        by.setdefault(int(a['item']['id']), []).append((u, q))
    rows = []
    for iid in sorted(by):
        l = sorted(by[iid]); tot = sum(q for _, q in l); run = 0; med = l[-1][0]
        for u, q in l:
            run += q
            if run >= tot / 2: med = u; break
        rows.append((iid, round(l[0][0]), round(med), tot, len(l)))
    return rows

def main():
    tok = token()
    j, lm = get('%s/data/wow/ruleset/%d/auctions/%d' % (API, RULESET, HOUSE), tok)
    auctions = list(j.get('auctions') or [])
    c = j.get('commodities'); com = None; how = ''
    if isinstance(c, list): com, how = c, 'in the house reply'
    elif isinstance(c, dict):
        if isinstance(c.get('auctions'), list): com, how = c['auctions'], 'in the house reply'
        else:
            href = c.get('href') or (c.get('key') or {}).get('href')
            if href:
                try: com, how = get(href, tok)[0].get('auctions') or [], 'from its link'
                except Exception as e: print('commodities link failed:', type(e).__name__)
    if com is None:
        try: com, how = get('%s/data/wow/ruleset/%d/auctions/%d/commodities' % (API, RULESET, HOUSE), tok)[0].get('auctions') or [], 'from the commodities path'
        except Exception as e: com = []; print('commodities path failed:', getattr(e, 'code', type(e).__name__))
    print('house %d: %d auctions, %d commodity listings %s' % (HOUSE, len(auctions), len(com), how))
    if not com: print('WARNING: no commodities, so cloth, herbs, ore and other stackables are missing from this snapshot.')
    rows = summarize(auctions + list(com))
    now = datetime.datetime.now(datetime.timezone.utc)
    snap = email.utils.parsedate_to_datetime(lm).astimezone(datetime.timezone.utc) if lm else now
    os.makedirs('out', exist_ok=True)
    name = 'out/h%d_%sZ.csv' % (HOUSE, snap.strftime('%Y-%m-%d_%H%M'))
    with open(name, 'w', newline='') as f:
        f.write('# house=%d ruleset=%d region=%s snapshot=%s fetched=%s\r\n' % (HOUSE, RULESET, REGION, snap.strftime('%Y-%m-%dT%H:%M:%SZ'), now.strftime('%Y-%m-%dT%H:%M:%SZ')))
        w = csv.writer(f, lineterminator='\r\n'); w.writerow(['itemId', 'min', 'median', 'quantity', 'listings']); w.writerows(rows)
    with open(os.environ.get('GITHUB_OUTPUT', os.devnull), 'a') as o: o.write('file=%s\nstamp=%s\n' % (name, snap.strftime('%Y-%m-%d_%H%M')))
    print('saved', name, len(rows), 'items')

if __name__ == '__main__':
    main()
