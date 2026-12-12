"""Serialise content-stream instructions without losing the hex strings the text layer relies on."""
import pikepdf


def unparse_hex_text(instructions) -> bytes:
    """Serialize content stream instructions, preserving hex strings on Tj/TJ when CIDs resemble ASCII."""
    chunks, batch = [], []

    def flush() -> None:
        if batch:
            chunks.append(pikepdf.unparse_content_stream(batch))
            batch.clear()

    for ins in instructions:
        op = str(ins.operator)
        if (op == "Tj" and len(ins.operands) == 1 and isinstance(ins.operands[0], pikepdf.String)) or (
            op == "TJ" and len(ins.operands) == 1 and isinstance(ins.operands[0], pikepdf.Array)
        ):
            if b"(" in pikepdf.unparse_content_stream([ins]):
                flush()
                if op == "Tj":
                    chunks.append(f"<{bytes(ins.operands[0]).hex()}> Tj".encode())
                else:
                    parts = [
                        f"<{bytes(x).hex()}>".encode()
                        if isinstance(x, pikepdf.String)
                        else pikepdf.unparse_content_stream([([x], pikepdf.Operator("x"))])[:-2]
                        for x in ins.operands[0]
                    ]
                    chunks.append(b"[ " + b" ".join(parts) + b" ] TJ")
                continue
        batch.append(ins)
    flush()
    return b"\n".join(chunks)
