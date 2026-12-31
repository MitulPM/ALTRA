#!/usr/bin/env python3
"""Optional hosted browser proof: exact consumer wheels, observed host Chrome; no sandbox bypass."""
import argparse,hashlib,importlib.metadata,json,os,subprocess
from pathlib import Path
from verify_catalog_ui import run
def qualify(binary,tiny,chrome):
    receipt={'schema':1,'browser_accepted':False,'sandbox_required':True,'wheel_versions':{k:importlib.metadata.version(k) for k in ('playwright','pyee','greenlet','typing-extensions')}}
    assert receipt['wheel_versions']=={'playwright':'1.62.0','pyee':'13.0.1','greenlet':'3.5.5','typing-extensions':'4.16.0'}
    # First do real native HTTP proof independently. Browser no-sandbox is never an option.
    receipt['native_http']=run(binary,tiny)
    try:
        chrome=chrome.resolve(strict=True);assert chrome.is_file() and os.access(chrome,os.X_OK)
        with chrome.open('rb') as f:receipt['chrome_executable_sha256']=hashlib.file_digest(f,'sha256').hexdigest()
        version=subprocess.run([str(chrome),'--version'],capture_output=True,timeout=20);assert version.returncode==0
        receipt['chrome_version']=version.stdout.decode().strip()
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            b=pw.chromium.launch(executable_path=str(chrome),headless=True,chromium_sandbox=True)
            assert 'Chrome' in receipt['chrome_version'] or 'Chromium' in receipt['chrome_version']
            b.close()
    except Exception as e:
        receipt.update(status='held_browser_missing_or_sandbox_launch',launch_error_type=type(e).__name__,launch_error_sha256=hashlib.sha256(str(e).encode()).hexdigest())
        return receipt
    # Interaction assertions are not swallowed; any failure propagates.
    receipt['browser']=run(binary,tiny,str(chrome))
    receipt['browser_accepted']=receipt['browser']['browser']['actual_chromium']
    receipt['status']='accepted_actual_sandboxed_browser' if receipt['browser_accepted'] else 'held_browser_not_exercised'
    return receipt
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('binary',type=Path);p.add_argument('tiny',type=Path);p.add_argument('chrome',type=Path);a=p.parse_args();print(json.dumps(qualify(a.binary.resolve(),a.tiny.resolve(),a.chrome),indent=2))
