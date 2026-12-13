"""Raw scan of decompressed content streams for markers, with context."""
import re
import sys

import pikepdf


def page_data(page):
    c = page.obj.get('/Contents')
    if c is None:
        return b''
    if isinstance(c, pikepdf.Array):
        return b'\n'.join(x.read_bytes() for x in c)
    return c.read_bytes()


def main(path):
    pdf = pikepdf.open(path)
    for pi, page in enumerate(pdf.pages):
        data = page_data(page)
        counts = {k: data.count(k.encode()) for k in ('ActualText', 'ReversedChars', '/Span', 'BDC', 'BMC')}
        print(f'page {pi+1}: len={len(data)} {counts}')
        for m in re.finditer(rb'ActualText|ReversedChars', data):
            print('   ...', data[max(0, m.start() - 100):m.start() + 140].replace(b'\n', b' ')[:240])


if __name__ == '__main__':
    main(sys.argv[1])
