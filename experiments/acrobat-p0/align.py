"""Align Acrobat's page words with the painted text of each /ActualText span."""
import json
import os
import sys

sys.path.insert(0, os.getcwd())

import pikepdf

import page_text

PDF = sys.argv[1]
ACRO = sys.argv[2]
PAGE = int(sys.argv[3])

pdf = pikepdf.open(PDF)
texts = page_text.read_pages(pdf)[2]
words = json.load(open(ACRO))[str(PAGE)]
page_texts = texts[PAGE - 1]

st = pdf.Root['/StructTreeRoot']
spans = []


def find_spans(node):
    if isinstance(node, pikepdf.Array):
        for k in node:
            find_spans(k)
    elif isinstance(node, pikepdf.Dictionary):
        if '/ActualText' in node and str(node.get('/S', '')) == '/Span':
            spans.append(node)
        find_spans(node.get('/K'))


find_spans(st['/K'])
print('spans in doc:', len(spans), 'acrobat words:', len(words))
for node in spans:
    pg = node.get('/Pg')
    # page index by objgen
    page_of = {p.obj.objgen: i for i, p in enumerate(pdf.pages)}
    pi = page_of.get(pg.objgen) if pg is not None else None
    if pi != PAGE - 1:
        continue
    actual = str(node['/ActualText'])
    k = node.get('/K')
    mcid = int(k['/MCID']) if isinstance(k, pikepdf.Dictionary) else int(k)
    raw = page_texts.get(mcid, '')
    print(f'--- mc{mcid} raw={len(raw)} actual={len(actual)}')
    # token match of actual in acrobat words
    tokens = actual.split()
    hits = []
    for i in range(len(words)):
        if words[i:i + len(tokens)] == tokens:
            hits.append(i)
    print('   actual exact hits at', hits)
    # raw tokens exact
    rt = raw.split()
    hits2 = [i for i in range(len(words)) if words[i:i + len(rt)] == rt]
    print('   raw    exact hits at', hits2)
    # reversed raw tokens
    rr = [t[::-1] for t in rt]
    hits3 = [i for i in range(len(words)) if words[i:i + len(rr)] == rr]
    print('   raw-rev exact hits at', hits3)
