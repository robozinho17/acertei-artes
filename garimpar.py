"""Acha posts bons pra comentar e guarda em achados.enc. Só LÊ, pela API oficial: não segue, não curte, não comenta.

  python garimpar.py        no GitHub, na carona do postar.yml, 2 vezes por dia (depois das 11h e das 18h)
  python garimpar.py --ja   garimpa agora
De onde vem: PERFIS (business_discovery, só conta profissional) e TAGS (busca por hashtag, limite da Meta: 30 tags por 7 dias).
Fica: imagem ou carrossel de até 5 fotos (a folha junta num cartão só), de até 30 h. Vídeo não. O repositório é público, então o arquivo vai cifrado com
garimpo.pem; a chave que abre fica só no PC. Ver a folha: folha.py.
"""
import datetime as d, json, os, pathlib, subprocess, sys
from postar import chamar, FUSO

AQUI = pathlib.Path(__file__).resolve().parent
SAIDA, HORAS, IDADE_H = AQUI / "achados.enc", (11, 18), 30
PERFIS = "teoeominimundo umsabadoqualquer bichinhosdejardim quadrinhosacidos will.tirando niquel.nausea devaneioshq o_capirotinho andredahmer laertegenial m0derno99 funktoonapp ordemdashqs vinigressanahq gabsy_ferreira etctirinhas suncatty5 rugsillustra batatinhafantasma humoremtirinhas".split()
TAGS = "tirinhasautorais quadrinhosnacionais tirinhasbrasileiras humordefamilia ilustracaobrasileira".split()
CAMPOS = "id,caption,media_type,media_url,permalink,timestamp,like_count,comments_count,children{media_type,media_url}"


def fotos(m):
    if m.get("media_type") == "IMAGE": return [m["media_url"]] if m.get("media_url") else []
    f = m.get("children", {}).get("data", []) if m.get("media_type") == "CAROUSEL_ALBUM" else []
    return [x["media_url"] for x in f] if 0 < len(f) <= 5 and all(x.get("media_type") == "IMAGE" and x.get("media_url") for x in f) else []


def serve(m, agora):
    if not fotos(m) or not m.get("timestamp"): return False
    return agora - d.datetime.strptime(m["timestamp"], "%Y-%m-%dT%H:%M:%S%z") <= d.timedelta(hours=IDADE_H)


def limpo(m, agora, **mais):
    h = (agora - d.datetime.strptime(m["timestamp"], "%Y-%m-%dT%H:%M:%S%z")).total_seconds() / 3600
    return {"link": m["permalink"], "fotos": fotos(m), "legenda": (m.get("caption") or "")[:220], "horas": round(h), "curtidas": m.get("like_count"), "comentarios": m.get("comments_count"), **mais}


def garimpar(conta, agora):
    achados, contas, erros = {}, 0, {}
    def erro(onde, e):
        k = f"{onde}: {str(e)[:160]}"; erros[k] = erros.get(k, 0) + 1
    for p in PERFIS:
        try:
            b = chamar("GET", conta, fields=f"business_discovery.username({p}){{followers_count,media.limit(6){{{CAMPOS}}}}}")["business_discovery"]; contas += 1
            for m in b.get("media", {}).get("data", []):
                if serve(m, agora): achados[m["permalink"]] = limpo(m, agora, de=p, seguidores=b.get("followers_count"))
        except Exception as e: erro("perfil", e)
    tags = 0
    for t in TAGS:
        try:
            i = chamar("GET", "ig_hashtag_search", user_id=conta, q=t)["data"][0]["id"]
            for m in chamar("GET", f"{i}/recent_media", user_id=conta, fields=CAMPOS, limit=50).get("data", []):
                if serve(m, agora): achados.setdefault(m["permalink"], limpo(m, agora, de="#" + t))
            tags += 1
        except Exception as e: erro("tag", e)
    # o registro é público: só contagem, nunca nome nem texto de ninguém
    print(f"perfis lidos {contas}/{len(PERFIS)}, tags lidas {tags}/{len(TAGS)}, posts que servem {len(achados)}")
    for k, n in erros.items(): print(f"  {n}x {k}")
    return list(achados.values()), {"perfis": contas, "tags": tags, "erros": erros}


def main():
    agora = d.datetime.now(FUSO); marca = AQUI / "garimpo.txt"; vez = f"{agora.date()} {max((h for h in HORAS if h <= agora.hour), default=0)}"
    if "--ja" not in sys.argv and marca.exists() and (agora.hour < HORAS[0] or marca.read_text().strip() == vez): print("Ainda não é hora de garimpar."); return
    itens, resumo = garimpar(os.environ["IG_USER_ID"], agora)
    r = subprocess.run(["openssl", "cms", "-encrypt", "-binary", "-aes256", "-outform", "DER", "-out", str(SAIDA), str(AQUI / "garimpo.pem")], input=json.dumps({"em": agora.isoformat(timespec="minutes"), "resumo": resumo, "itens": itens}, ensure_ascii=False).encode(), capture_output=True)
    if r.returncode: sys.exit("não cifrou: " + r.stderr.decode()[:200])
    marca.write_text(vez + "\n")


if __name__ == "__main__": main()
