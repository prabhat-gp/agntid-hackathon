# python3 scripts/desc_len.py : character count of the Project description block in SUBMISSION.md (form limit 3,000)
t = open('SUBMISSION.md').read()
d = t[t.index('## Project description'):].split('```text\n')[1].split('\n```')[0]
print(len(d), 'chars', 'OK' if len(d) <= 3000 else 'TOO LONG')
