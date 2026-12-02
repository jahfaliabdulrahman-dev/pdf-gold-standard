#!/usr/bin/env python3
"""PR-15 stage A — build a real LibreOffice Writer form and export it to PDF.

The embedded UNO Python is killed by macOS code signing on this host, so the
form is built by a Basic macro in a THROWAWAY LibreOffice profile (the owner's
profile is never touched). The macro creates five TextField controls, sets
their dummy values, and exports with ExportFormFields=True.

Usage:
  python3 fill_libreoffice.py --out lo-form.pdf --values values.json
"""
import argparse
import json
import os
import shutil
import subprocess
import tempfile

MODULE = r'''<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE script:module PUBLIC "-//OpenOffice.org//DTD OfficeDocument 1.0//EN" "module.dtd">
<script:module xmlns:script="http://openoffice.org/2000/script" script:name="Module1" script:language="StarBasic">
Sub MakeForm
  On Error Goto ErrHandler
  Dim oDoc As Object, oText As Object, oCursor As Object
  Dim oForms As Object, oForm As Object, oField As Object, oShape As Object
  Dim args()
  oDoc = StarDesktop.loadComponentFromURL("private:factory/swriter", "_blank", 0, args())
  oText = oDoc.getText()
  oCursor = oText.createTextCursor()
  oText.insertString(oCursor, "نموذج طلب خدمة", False)
  oText.insertControlCharacter(oCursor, com.sun.star.text.ControlCharacter.PARAGRAPH_BREAK, False)
  Dim labels(4) As String, vals(4) As String, names(4) As String
  labels = Array("الاسم الكامل", "اسم المنشأة", "العنوان", "الرقم الضريبي", "ملاحظات")
  vals = Array(__VALS__)
  names = Array("name", "org", "addr", "vat", "note")
  oForms = oDoc.getDrawPage().getForms()
  oForm = oDoc.createInstance("com.sun.star.form.component.Form")
  oForms.insertByName("Form1", oForm)
  Dim i As Integer
  For i = 0 To 4
    oText.insertString(oCursor, labels(i) + ": ", False)
    oField = oDoc.createInstance("com.sun.star.form.component.TextField")
    oField.Name = names(i)
    oField.DefaultText = vals(i)
    oForm.insertByName(names(i), oField)
    oShape = oDoc.createInstance("com.sun.star.drawing.ControlShape")
    Dim p As New com.sun.star.awt.Point
    Dim s As New com.sun.star.awt.Size
    p.X = 2000 : p.Y = 3500 + i * 1400
    s.Width = 12000 : s.Height = 700
    oShape.Position = p
    oShape.Size = s
    oShape.Control = oField
    oDoc.getDrawPage().add(oShape)
    oText.insertControlCharacter(oCursor, com.sun.star.text.ControlCharacter.PARAGRAPH_BREAK, False)
  Next i
  Dim props(1) As New com.sun.star.beans.PropertyValue
  props(0).Name = "FilterName" : props(0).Value = "writer_pdf_Export"
  Dim fd(0) As New com.sun.star.beans.PropertyValue
  fd(0).Name = "ExportFormFields" : fd(0).Value = True
  props(1).Name = "FilterData" : props(1).Value = fd()
  oDoc.storeToURL("__OUT__", props())
  oDoc.close(False)
  Exit Sub
ErrHandler:
  Dim f As Integer
  f = FreeFile
  Open "__LOG__" For Output As #f
  Print #f, "ERROR " + Err + " " + Error$
  Close #f
End Sub
</script:module>
'''

SCRIPT_XLC = '''<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE library:libraries PUBLIC "-//OpenOffice.org//DTD OfficeDocument 1.0//EN" "libraries.dtd">
<library:libraries xmlns:library="http://openoffice.org/2000/library" xmlns:xlink="http://www.w3.org/1999/xlink">
 <library:library library:name="Standard" library:link="false"/>
</library:libraries>
'''
SCRIPT_XLB = '''<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE library:library PUBLIC "-//OpenOffice.org//DTD OfficeDocument 1.0//EN" "library.dtd">
<library:library xmlns:library="http://openoffice.org/2000/library" library:name="Standard" library:readonly="false" library:passwordprotected="false">
 <library:element library:name="Module1"/>
</library:library>
'''
DIALOG_XLB = '''<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE library:library PUBLIC "-//OpenOffice.org//DTD OfficeDocument 1.0//EN" "library.dtd">
<library:library xmlns:library="http://openoffice.org/2000/library" library:name="Standard" library:readonly="false" library:passwordprotected="false">
</library:library>
'''


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--values", required=True)
    ap.add_argument("--keep-profile", action="store_true")
    a = ap.parse_args()
    values = json.load(open(a.values, encoding="utf-8"))
    profile = tempfile.mkdtemp(prefix="pr15-lo-profile-")
    out = os.path.abspath(a.out)
    log = os.path.join(profile, "macro.log")
    quoted = ", ".join('"' + values.get(k, "").replace('"', "'") + '"'
                       for k in ("name", "org", "addr", "vat", "note"))
    module = (MODULE.replace("__VALS__", quoted)
              .replace("__OUT__", "file://" + out)
              .replace("__LOG__", log))
    env = dict(os.environ)
    soffice = shutil.which("soffice") or shutil.which("libreoffice")
    if not soffice:
        raise SystemExit("REFUSED — soffice is not on PATH")
    # FIRST initialize the profile: LibreOffice writes its default Basic
    # library on first start and would overwrite ours. Only then write the
    # throwaway module.
    init = [soffice, "--headless", "--terminate_after_init",
            "-env:UserInstallation=file://" + profile]
    subprocess.run(init, env=env, capture_output=True, text=True, timeout=120)
    basic = os.path.join(profile, "user", "basic")
    os.makedirs(os.path.join(basic, "Standard"), exist_ok=True)
    open(os.path.join(basic, "script.xlc"), "w").write(SCRIPT_XLC)
    open(os.path.join(basic, "dialog.xlc"), "w").write(SCRIPT_XLC)
    open(os.path.join(basic, "Standard", "script.xlb"), "w").write(SCRIPT_XLB)
    open(os.path.join(basic, "Standard", "dialog.xlb"), "w").write(DIALOG_XLB)
    with open(os.path.join(basic, "Standard", "Module1.xba"), "w", encoding="utf-8") as fh:
        fh.write(module)
    cmd = [soffice, "--headless", "--invisible", "--norestore",
           "-env:UserInstallation=file://" + profile,
           "macro:///Standard.Module1.MakeForm"]
    result = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=180)
    if result.returncode != 0:
        print(result.stdout[-1000:])
        print(result.stderr[-1000:])
        raise SystemExit(f"REFUSED — soffice exited {result.returncode}")
    if not os.path.exists(out):
        if os.path.exists(log):
            print(open(log, encoding="utf-8").read())
        raise SystemExit("REFUSED — the macro did not write the PDF")
    if os.path.exists(log):
        print(open(log, encoding="utf-8").read())
    if not a.keep_profile:
        shutil.rmtree(profile, ignore_errors=True)
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
