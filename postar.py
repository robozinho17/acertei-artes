"""Posta no Instagram do acertei. o que chegou na hora: 1 post e 1 story por rodada, no máximo.

Roda no GitHub de hora em hora. Lê fila.json e artes/, anota em estado.json. Sem biblioteca de fora.
  python postar.py --teste                    mostra o que faria agora, sem falar com o Instagram
  python postar.py --conta                    só lê o nome da conta, pra provar o token
  python postar.py --teste --agora 2026-12-24T12:10
Segredo: IG_TOKEN. Não secreto: IG_USER_ID (número da conta) e ENDERECO_ARTES (link público da pasta artes).

Travas (as do Peneira, que já postou o mesmo post três vezes):
  - "liberado": false na fila = não posta nada, nunca;
  - antes de postar confere o perfil (80 primeiras letras da legenda); se não der pra conferir, não posta;
  - erro no envio: confere se saiu mesmo assim antes de contar falha; 3 falhas = para e espera alguém olhar;
  - atrasados saem com 2 h de intervalo; story com mais de 12 h de atraso é pulado.
"""
import argparse, datetime as d, json, os, pathlib, sys, time, urllib.error, urllib.parse, urllib.request

API = "https://graph.facebook.com/v23.0"
FUSO = d.timezone(d.timedelta(hours=-3))
HORA_INICIO, HORA_FIM, TENTATIVAS, INTERVALO_H, STORY_VENCE_H = 7, 23, 3, 2, 12
AQUI = pathlib.Path(__file__).resolve().parent
PAUSA = 3


def chamar(metodo, caminho, **campos):
    dados = urllib.parse.urlencode({**campos, "access_token": os.environ["IG_TOKEN"].strip()})
    url = f"{API}/{caminho}"
    req = urllib.request.Request(f"{url}?{dados}") if metodo == "GET" else urllib.request.Request(url, data=dados.encode(), method="POST")
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        try: msg = json.loads(e.read())["error"]["message"]
        except Exception: msg = "sem detalhe"
        raise RuntimeError(f"{e.code}: {msg}".replace(os.environ["IG_TOKEN"].strip(), "***")) from None


def esperar(caixa):
    for _ in range(40):
        s = chamar("GET", caixa, fields="status_code").get("status_code")
        if s == "FINISHED": return
        if s in ("ERROR", "EXPIRED"): raise RuntimeError(f"o Instagram recusou a imagem ({s})")
        time.sleep(PAUSA)
    raise RuntimeError("o Instagram demorou demais")


def publicar(conta, item, legenda, base):
    urls = [f"{base.rstrip('/')}/{n}" for n in item["telas"]]
    def caixa(**c):
        i = chamar("POST", f"{conta}/media", **c)["id"]; esperar(i); return i
    if item["tipo"] == "story": c = caixa(image_url=urls[0], media_type="STORIES")
    elif len(urls) == 1: c = caixa(image_url=urls[0], caption=legenda)
    else: c = caixa(media_type="CAROUSEL", children=",".join([caixa(image_url=u, is_carousel_item="true") for u in urls]), caption=legenda)
    return chamar("POST", f"{conta}/media_publish", creation_id=c)["id"]


def curta(t): return " ".join((t or "").split())[:80]


def ja_saiu(conta, item):
    """id do que já está no perfil, ou None. Story não tem legenda: vale o que entrou no ar depois da hora marcada."""
    if item["tipo"] == "post":
        alvo = {curta(item["antes"]), curta(item["depois"])}
        for m in chamar("GET", f"{conta}/media", fields="id,caption", limit=40).get("data", []):
            if curta(m.get("caption")) in alvo: return m["id"]
    else:
        for m in chamar("GET", f"{conta}/stories", fields="id,timestamp").get("data", []):
            if d.datetime.strptime(m["timestamp"], "%Y-%m-%dT%H:%M:%S%z") >= d.datetime.fromisoformat(item["quando"]): return m["id"]
    return None


def escolher(fila, estado, agora):
    """No máximo um post e um story, o mais antigo que já venceu."""
    escolhidos = []
    for tipo in ("post", "story"):
        ult = max((d.datetime.fromisoformat(e["em"]) for e in estado.values() if e.get("status") == "postado" and e.get("tipo") == tipo), default=None)
        if tipo == "post" and ult and agora - ult < d.timedelta(hours=INTERVALO_H) - d.timedelta(minutes=10): continue
        for i in sorted((x for x in fila["itens"] if x["tipo"] == tipo), key=lambda x: x["quando"]):
            e, q = estado.get(i["id"], {}), d.datetime.fromisoformat(i["quando"])
            if e.get("status") in ("postado", "pulado") or e.get("falhas", 0) >= TENTATIVAS or q > agora: continue
            if tipo == "story" and agora - q > d.timedelta(hours=STORY_VENCE_H):
                estado[i["id"]] = {"status": "pulado", "tipo": tipo, "motivo": "passou da hora"}; print(f"{i['id']}: story passou da hora, pulado"); continue
            escolhidos.append(i); break
    return escolhidos


def rodada(fila, estado, agora, teste, conta="", base=""):
    if not fila.get("liberado") and not teste: print("Fila ainda não liberada. Nada postado."); return
    if not HORA_INICIO <= agora.hour < HORA_FIM: print("Fora do horário."); return
    for i in escolher(fila, estado, agora):
        legenda = i.get("depois" if fila.get("site_no_ar") else "antes", "")
        if teste: print(f"(teste) postaria {i['tipo']} {i['id']}, {len(i['telas'])} tela(s): {i['titulo']}"); continue
        def anota(**k): estado[i["id"]] = {"tipo": i["tipo"], "em": agora.isoformat(timespec="seconds"), **k}
        antes = estado.get(i["id"], {})
        try: achado = ja_saiu(conta, i)
        except Exception as e: print(f"{i['id']}: não deu pra conferir o perfil ({e}). Fica pra próxima."); continue
        if achado: anota(status="postado", midia=achado, obs="já estava no perfil"); print(f"{i['id']}: já estava no perfil"); continue
        try:
            anota(status="postado", midia=publicar(conta, i, legenda, base)); print(f"{i['id']}: postado")
        except Exception as e:
            time.sleep(PAUSA * 7)
            try: achado = ja_saiu(conta, i)
            except Exception as e2: anota(status="incerto", falhas=antes.get("falhas", 0), motivo=f"{e} | {e2}"[:300]); print(f"{i['id']}: incerto, confere na próxima"); continue
            if achado: anota(status="postado", midia=achado, obs=f"deu erro mas saiu: {e}"[:200]); print(f"{i['id']}: deu erro, mas saiu")
            else: anota(status="erro", falhas=antes.get("falhas", 0) + 1, motivo=str(e)[:300]); print(f"{i['id']}: ERRO {antes.get('falhas', 0) + 1} de {TENTATIVAS}: {e}")


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--teste", action="store_true"); ap.add_argument("--conta", action="store_true", help="só confere se o token abre a conta certa"); ap.add_argument("--agora"); ap.add_argument("--fila", default=str(AQUI / "fila.json"))
    a = ap.parse_args()
    if a.conta:
        c = os.environ["IG_USER_ID"]
        print("Conta:", chamar("GET", c, fields="username").get("username"), "| posts no perfil:", len(chamar("GET", f"{c}/media", fields="id").get("data", [])), "| stories no ar:", len(chamar("GET", f"{c}/stories", fields="id").get("data", []))); return
    fila = json.loads(pathlib.Path(a.fila).read_text(encoding="utf-8")); arq = AQUI / "estado.json"
    estado = json.loads(arq.read_text(encoding="utf-8")) if arq.exists() else {}
    if a.agora and not a.teste: sys.exit("--agora só vale com --teste")
    agora = d.datetime.fromisoformat(a.agora).replace(tzinfo=FUSO) if a.agora else d.datetime.now(FUSO)
    conta, base = os.environ.get("IG_USER_ID", ""), os.environ.get("ENDERECO_ARTES", "")
    if not a.teste and not (conta and base and os.environ.get("IG_TOKEN", "").strip()): print("Falta configurar. Nada postado."); return
    rodada(fila, estado, agora, a.teste, conta, base)
    if not a.teste: arq.write_text(json.dumps(estado, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__": main()
