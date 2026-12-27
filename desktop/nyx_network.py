"""Nyxos transport. Only the read-only catalog can change transports."""
import ctypes as c
import io
import json
import os
import socket
import ssl
import threading
import urllib.error
import urllib.request

BASE = "https://api.nyxos.shop"
CATALOG = BASE + "/v1/models"
context = threading.local()


class Strict(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def native(req, timeout, limit):
    """Synchronous WinHTTP with Windows certificate checks and automatic proxy."""
    api = c.WinDLL("winhttp", use_last_error=True)
    ptr, num, text = c.c_void_p, c.c_uint32, c.c_wchar_p
    handles = []

    def invoke(name, types, *args, handle=False):
        f = getattr(api, "WinHttp"+name)
        f.argtypes = types
        f.restype = ptr if handle else c.c_int
        value = f(*args)
        if not value:
            raise c.WinError(c.get_last_error())
        if handle:
            handles.append(value)
        return value

    url = req.full_url
    if url not in (CATALOG, BASE+"/v1/messages", BASE+"/v1/chat/completions"):
        raise ValueError("Invalid Nyxos endpoint")
    try:
        session = invoke("Open",[text,num,text,text,num],"BridgeStudio/5.5",4,None,None,0,handle=True)
        invoke("SetTimeouts",[ptr,num,num,num,num],session,4000,5000,10000,int(timeout*1000))
        conn = invoke("Connect",[ptr,text,num,num],session,"api.nyxos.shop",443,0,handle=True)
        h = invoke("OpenRequest",[ptr,text,text,text,text,ptr,num],conn,req.get_method(),
                   url[len(BASE):],None,None,None,0x00800000,handle=True)
        # WINHTTP_OPTION_DISABLE_FEATURE: cookies, redirects, implicit auth.
        disabled = num(1 | 2 | 4)
        invoke("SetOption",[ptr,num,ptr,num],h,63,c.byref(disabled),4)
        headers = "".join(k+": "+v+"\r\n" for k,v in req.header_items())
        body = req.data or b""
        invoke("SendRequest",[ptr,text,num,ptr,num,num,ptr],h,headers,len(headers),
               body,len(body),len(body),None)
        invoke("ReceiveResponse",[ptr,ptr],h,None)
        code, size = num(), num(4)
        invoke("QueryHeaders",[ptr,num,text,ptr,ptr,ptr],h,19|0x20000000,None,
               c.byref(code),c.byref(size),None)
        buf, n, raw = c.create_string_buffer(65536), num(), bytearray()
        while len(raw)<=limit:
            invoke("ReadData",[ptr,ptr,num,ptr],h,buf,len(buf),c.byref(n))
            if not n.value:
                break
            raw.extend(buf.raw[:n.value])
        if code.value != 200:
            raise urllib.error.HTTPError(url,code.value,"Nyxos",{},io.BytesIO(raw[:8192]))
        return bytes(raw[:limit])
    finally:
        for handle in reversed(handles):
            api.WinHttpCloseHandle(ptr(handle))


def fetch(req, timeout, limit, windows):
    if windows:
        return native(req, timeout, limit)
    with urllib.request.build_opener(Strict).open(req,timeout=timeout) as r:
        return r.read(limit)


def generation(req, timeout):
    # Same thread as the successful preflight. Never replay a paid POST.
    return io.BytesIO(fetch(req, timeout, 512000, getattr(context,"windows",False)))


def reason(error):
    if isinstance(error,urllib.error.HTTPError):
        status=error.code
        return {401:"Nyxos отклонил ключ (HTTP 401).",
                403:"Доступ к каталогу Nyxos запрещён (HTTP 403). Проверьте ограничения сети и ключа.",
                407:"Прокси требует авторизации (HTTP 407).",
                429:"Слишком много проверок (HTTP 429). Подождите перед повтором."}.get(status,f"Каталог Nyxos вернул HTTP {status}.")
    error=getattr(error,"reason",error)
    code=getattr(error,"winerror",None)
    if isinstance(error,socket.gaierror) or code in (12007,11001):
        return "DNS не нашёл api.nyxos.shop."
    if isinstance(error,ssl.SSLError) or code in (12175,12037,12038,12045,12157):
        return "Ошибка TLS. Проверьте дату, время и сертификаты Windows."
    if isinstance(error,TimeoutError) or code in (12002,10060):
        return "Время ожидания api.nyxos.shop истекло."
    if isinstance(error,(ValueError,KeyError,TypeError)):
        return "Вместо каталога Nyxos пришёл неожиданный ответ. Проверьте фильтры сети."
    return "Не удалось подключиться к api.nyxos.shop"+(f" (Windows {code})" if code else "")+"."


class CatalogError(ValueError):
    pass


def models(key):
    req=urllib.request.Request(CATALOG,headers={"Authorization":"Bearer "+key,"Accept":"application/json"})
    errors=[]
    for windows in ((False,True) if os.name=="nt" else (False,)):
        try:
            rows=json.loads(fetch(req,9,1000000,windows))["data"]
            if not isinstance(rows,list) or not rows:
                raise ValueError()
            ids={row["id"] for row in rows}
            context.windows=windows
            return ids
        except Exception as exc:
            errors.append(reason(exc))
            if isinstance(exc,urllib.error.HTTPError) and exc.code in (401,402,429):
                break
    raise CatalogError(" ".join(dict.fromkeys(errors)))


def diagnose():
    report=[]
    for windows in ((False,True) if os.name=="nt" else (False,)):
        label="Windows" if windows else "Studio"
        try:
            fetch(urllib.request.Request(CATALOG),9,4096,windows)
            result="Ответ без ключа. Требуется проверка с ключом."
        except urllib.error.HTTPError as exc:
            result="Доступен (401 без ключа)" if exc.code==401 else reason(exc)
        except Exception as exc:
            result=reason(exc)
        report.append(label+" — "+result)
    return dict(report=" · ".join(report))
