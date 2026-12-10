"""Dump marked-content blocks (BDC/BMC) and their painted text, page by page.

Used to compare the two pages Acrobat decodes as duplicated/reversed (2 and 10) with their neighbours.
"""
import sys

import pikepdf


def strings_of(operands):
    out = []
    for op in operands:
        if isinstance(op, pikepdf.String):
            out.append(str(op))
        elif isinstance(op, pikepdf.Array):
            out.extend(strings_of(op))
    return ''.join(out)


def blocks(source):
    """Yield (tag, props, text) for each outermost BDC/BMC ... EMC block."""
    stack = []
    out = []
    for operands, operator in pikepdf.parse_content_stream(source):
        op = str(operator)
        if op in ('BDC', 'BMC'):
            tag = str(operands[0]) if operands else '?'
            props = operands[1] if op == 'BDC' and len(operands) > 1 else None
            stack.append([tag, props, []])
        elif op == 'EMC':
            if stack:
                blk = stack.pop()
                if not stack:
                    out.append((blk[0], blk[1], ''.join(blk[2])))
        elif op in ('Tj', 'TJ', "'", '"'):
            text = strings_of(operands)
            for frame in stack:
                frame[2].append(text)
    return out


def main(path):
    pdf = pikepdf.open(path)
    for pi, page in enumerate(pdf.pages):
        contents = page.obj.get('/Contents')
        if contents is None:
            continue
        bl = blocks(page)
        at = [(t, p, x) for t, p, x in bl if p is not None and '/ActualText' in repr(p)]
        rev = [b for b in bl if '/ReversedChars' in b[0] or (b[1] is not None and 'ReversedChars' in repr(b[1]))]
        print(f'== page {pi+1}: blocks={len(bl)} ActualText={len(at)} ReversedChars={len(rev)}')
        for tag, props, text in at:
            keys = list(props.keys()) if props is not None else []
            actual = props.get('/ActualText') if props is not None else None
            print(f'   tag={tag} keys={keys} actual={str(actual)[:60]!r} painted={text[:60]!r}')


if __name__ == '__main__':
    main(sys.argv[1])
