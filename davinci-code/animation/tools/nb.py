"""调用 opencode 的 Nano Banana 2.1（gemini-nano-banana-2.1）做图像编辑。"""
import base64
import json
import sys
import time
import urllib.request

URL = 'https://opencode.ai/inference/google/v1beta/models/gemini-nano-banana-2.1:generateContent'


def edit(image_path, prompt, out_path, retries=3):
    data = base64.b64encode(open(image_path, 'rb').read()).decode()
    body = {
        'contents': [{'role': 'user', 'parts': [
            {'inline_data': {'mime_type': 'image/png', 'data': data}},
            {'text': prompt}]}],
        'generationConfig': {'responseModalities': ['TEXT', 'IMAGE']},
    }
    req = urllib.request.Request(URL, data=json.dumps(body).encode(), method='POST',
                                 headers={'Content-Type': 'application/json', 'x-goog-api-key': 'dummy',
                                          'User-Agent': 'ai-sdk/google'})
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(req, timeout=300) as r:
                resp = json.loads(r.read())
            break
        except urllib.error.HTTPError as e:
            msg = e.read().decode(errors='replace')[:500]
            print(f'HTTP {e.code}: {msg}', file=sys.stderr)
            if attempt == retries - 1:
                raise
            time.sleep(5 * (attempt + 1))
    texts = []
    for cand in resp.get('candidates', []):
        for part in cand.get('content', {}).get('parts', []):
            inline = part.get('inline_data') or part.get('inlineData')
            if inline:
                open(out_path, 'wb').write(base64.b64decode(inline['data']))
                return out_path, ' '.join(texts)
            if 'text' in part:
                texts.append(part['text'])
    raise RuntimeError('没有返回图片：' + json.dumps(resp, ensure_ascii=False)[:800])


if __name__ == '__main__':
    print(edit(sys.argv[1], sys.argv[2], sys.argv[3]))


def generate(image_paths, prompt, out_path, aspect='16:9', retries=3):
    """多张参考图 + 文字提示生成新图（封面用）。"""
    parts = [{'inline_data': {'mime_type': 'image/png', 'data': base64.b64encode(open(p, 'rb').read()).decode()}}
             for p in image_paths]
    parts.append({'text': prompt})
    body = {'contents': [{'role': 'user', 'parts': parts}],
            'generationConfig': {'responseModalities': ['TEXT', 'IMAGE'], 'imageConfig': {'aspectRatio': aspect}}}
    req = urllib.request.Request(URL, data=json.dumps(body).encode(), method='POST',
                                 headers={'Content-Type': 'application/json', 'x-goog-api-key': 'dummy',
                                          'User-Agent': 'ai-sdk/google'})
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(req, timeout=300) as r:
                resp = json.loads(r.read())
            break
        except urllib.error.HTTPError as e:
            print(f'HTTP {e.code}: {e.read().decode(errors="replace")[:500]}', file=sys.stderr)
            if attempt == retries - 1:
                raise
            time.sleep(5 * (attempt + 1))
    for cand in resp.get('candidates', []):
        for part in cand.get('content', {}).get('parts', []):
            inline = part.get('inline_data') or part.get('inlineData')
            if inline:
                open(out_path, 'wb').write(base64.b64decode(inline['data']))
                return out_path
    raise RuntimeError('没有返回图片：' + json.dumps(resp, ensure_ascii=False)[:800])
