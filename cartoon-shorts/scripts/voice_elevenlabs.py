"""Narration through the ElevenLabs API (standard library only).

  voice_elevenlabs.py voices                      list the account's pre-made voices
  voice_elevenlabs.py say VOICE_ID TEXT_FILE OUT  write OUT as a 44.1 kHz mp3

The key is added by the environment's network proxy (secret for api.elevenlabs.io, header xi-api-key).
"""
import json, os, sys, urllib.error, urllib.request

API = 'https://api.elevenlabs.io'
KEY = os.environ.get('ELEVENLABS_API_KEY', 'set-by-proxy')


def call(path, body=None):
    data = json.dumps(body).encode() if body else None
    req = urllib.request.Request(API + path, data, {'xi-api-key': KEY, 'Content-Type': 'application/json'})
    try:
        return urllib.request.urlopen(req, timeout=120).read()
    except urllib.error.HTTPError as e:
        sys.exit(f'HTTP {e.code}: {e.read().decode(errors="replace")[:400]}')


if sys.argv[1:] == ['voices']:
    for v in json.loads(call('/v1/voices'))['voices']:
        if v.get('category') == 'premade':
            print(v['voice_id'], v['name'], v.get('labels'))
elif len(sys.argv) == 5 and sys.argv[1] == 'say':
    text = open(sys.argv[3], encoding='utf-8').read()
    audio = call(f'/v1/text-to-speech/{sys.argv[2]}?output_format=mp3_44100_128',
                 {'text': text, 'model_id': 'eleven_v4', 'language_code': 'ru', 'voice_settings': {'stability': 0.4, 'similarity_boost': 0.75}})
    open(sys.argv[4], 'wb').write(audio)
    print(len(text), 'characters,', len(audio), 'bytes')
else:
    sys.exit(__doc__)
