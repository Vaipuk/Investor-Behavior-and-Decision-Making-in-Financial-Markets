import json
data = json.load(open('cookies.json'))
names = [c['name'] for c in data] if isinstance(data, list) else list(data.keys())
print('Cookie count:', len(names))
print('auth_token present:', 'auth_token' in names)
print('ct0 present:', 'ct0' in names)
print('twid present:', 'twid' in names)
print()
print('All cookie names:', names)
