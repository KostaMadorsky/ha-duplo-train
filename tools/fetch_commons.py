"""Download audio files and their licence details from Wikimedia Commons.

Usage: py -3 -I fetch_commons.py <out dir> "<File title without File:>" ...
Saves each file and <out dir>/meta.json (title, page, licence, author). Waits
and retries when Commons rate-limits, and skips files it already has.
"""
import json, sys, urllib.parse, urllib.request, urllib.error, time, os, re
sys.stdout.reconfigure(encoding='utf-8')
UA = {'User-Agent': 'duplo-sound-fetch/1.0 (personal project)'}
out = sys.argv[1]; titles = sys.argv[2:]
os.makedirs(out, exist_ok=True)
def req(url):
    for i in range(6):
        try:
            time.sleep(2)
            return urllib.request.urlopen(urllib.request.Request(url, headers=UA)).read()
        except urllib.error.HTTPError as e:
            if e.code != 429: raise
            time.sleep(30 * (i + 1))
    raise SystemExit('throttled: ' + url)
mp = os.path.join(out, 'meta.json')
meta = json.load(open(mp, encoding='utf-8')) if os.path.exists(mp) else {}
for t in titles:
    q = urllib.parse.urlencode({'action':'query','titles':'File:'+t,'prop':'imageinfo','iiprop':'url|extmetadata','format':'json','iiextmetadatafilter':'LicenseShortName|Artist|LicenseUrl'})
    pg = next(iter(json.loads(req('https://commons.wikimedia.org/w/api.php?'+q))['query']['pages'].values()))
    ii = pg['imageinfo'][0]; m = ii['extmetadata']
    name = re.sub(r'[^A-Za-z0-9.]+', '_', t)
    if name in meta: continue
    fp = os.path.join(out, name)
    if not (os.path.exists(fp) and os.path.getsize(fp)):
        open(fp, 'wb').write(req(ii['url']))
    meta[name] = {'title': t, 'page': ii['descriptionurl'], 'license': m.get('LicenseShortName',{}).get('value'),
                  'license_url': m.get('LicenseUrl',{}).get('value'), 'artist': re.sub('<[^>]+>','',m.get('Artist',{}).get('value','')).strip()}
    print(name, meta[name]['license'])
    json.dump(meta, open(mp, 'w', encoding='utf-8'), indent=1, ensure_ascii=False)
json.dump(meta, open(os.path.join(out, 'meta.json'), 'w', encoding='utf-8'), indent=1, ensure_ascii=False)
