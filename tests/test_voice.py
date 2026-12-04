import json,base64
import httpx,pytest
from donna import voice

async def test_gemini_voice_transcript_and_header(monkeypatch):
    async def convert(data):
        assert data==b'ogg';return b'mp3'
    monkeypatch.setattr(voice,'ogg_to_mp3',convert)
    def handler(req):
        assert req.headers['x-goog-api-key']=='fake' and 'fake' not in str(req.url)
        assert req.url.path.endswith('gemini-flash-lite-latest:generateContent')
        payload=json.loads(req.content);audio=payload['contents'][0]['parts'][1]['inlineData']
        assert audio['mimeType']=='audio/mpeg' and base64.b64decode(audio['data'])==b'mp3'
        assert 'tools' not in payload
        return httpx.Response(200,json={'candidates':[{'finishReason':'STOP','content':{'parts':[{'text':'فردا ساعت ده تماس بگیر'}]}}]})
    assert await voice.transcribe_gemini(b'ogg','fake','gemini-flash-lite-latest',transport=httpx.MockTransport(handler))=='فردا ساعت ده تماس بگیر'

async def test_gemini_voice_rejects_incomplete(monkeypatch):
    async def convert(data):return b'mp3'
    monkeypatch.setattr(voice,'ogg_to_mp3',convert)
    with pytest.raises(RuntimeError,match='Incomplete'):
        await voice.transcribe_gemini(b'ogg','fake','gemini-flash-lite-latest',transport=httpx.MockTransport(lambda _:httpx.Response(200,json={'candidates':[{'finishReason':'MAX_TOKENS'}]})))

async def test_gemini_voice_empty_and_bad_response(monkeypatch):
    async def convert(data):return b'mp3'
    monkeypatch.setattr(voice,'ogg_to_mp3',convert)
    assert await voice.transcribe_gemini(b'ogg','fake','gemini-flash-lite-latest',transport=httpx.MockTransport(lambda _:httpx.Response(200,json={})))==''
    with pytest.raises(RuntimeError,match='429'):
        await voice.transcribe_gemini(b'ogg','fake','gemini-flash-lite-latest',transport=httpx.MockTransport(lambda _:httpx.Response(429)))
