"""Anota 1 vez por dia os números do @souacertei em numeros.json. Só lê: não posta, não segue, não comenta.

  python medir.py          no GitHub, na carona do postar.yml; só mede na 1ª rodada depois das 21h
  python medir.py --ja     mede agora
  python medir.py --ver    mostra a tabela, sem falar com o Instagram (rodar na cópia do repositório)
Só guarda totais (views, envios, salvos, seguidores). Nome de quem curtiu ou comentou não entra: o repositório é público.
"""
import datetime as d, json, os, pathlib, sys
from postar import chamar, FUSO

AQUI = pathlib.Path(__file__).resolve().parent
SAIDA = AQUI / "numeros.json"
HORA = 21
COMUNS = ["views", "reach", "likes", "comments", "shares", "saved"]
METRICAS = {"post": COMUNS + ["follows", "profile_visits"], "reel": COMUNS + ["ig_reels_avg_watch_time"], "story": ["views", "reach", "shares", "follows"]}


def ler(arq, vazio): return json.loads(arq.read_text(encoding="utf-8")) if arq.exists() else vazio


def valores(midia, nomes):
    """Pede tudo junto; se uma métrica não valer pra aquela mídia, pede uma por uma. Devolve (números, primeiro erro)."""
    def pede(n):
        r = chamar("GET", f"{midia}/insights", metric=",".join(n)).get("data", [])
        return {x["name"]: x["values"][0]["value"] if x.get("values") else x.get("total_value", {}).get("value") for x in r}
    try: return pede(nomes), None
    except Exception as e: erro = str(e)
    certo = {}
    for n in nomes:
        try: certo.update(pede([n]))
        except Exception: pass
    return certo, None if certo else erro


def medir(estado, numeros, agora, conta):
    perfil = chamar("GET", conta, fields="followers_count,follows_count,media_count")
    numeros.setdefault("dias", {})[agora.date().isoformat()] = {"seguidores": perfil.get("followers_count"), "seguindo": perfil.get("follows_count"), "posts": perfil.get("media_count")}
    itens = numeros.setdefault("itens", {})
    for i, e in estado.items():
        midia, idade = str(e.get("midia", "")), agora - d.datetime.fromisoformat(e["em"]) if e.get("em") else None
        if e.get("status") != "postado" or not midia.isdigit(): continue
        if idade > d.timedelta(hours=24 if e["tipo"] == "story" else 24 * 30): continue   # story some em 24 h; post para de mudar
        v, erro = valores(midia, METRICAS[e["tipo"]])
        if v: itens[i] = {"tipo": e["tipo"], "saiu": e["em"][:16], "medido": agora.isoformat(timespec="minutes")[:16], **v}
        elif erro: print(f"{i}: sem número ({erro})")
    return numeros


def ver(numeros):
    for dia, x in sorted(numeros.get("dias", {}).items())[-10:]: print(dia, "seguidores", x["seguidores"], "| seguindo", x["seguindo"], "| posts", x["posts"])
    titulos = {x["id"]: x["titulo"] for x in ler(AQUI / "fila.json", {"itens": []})["itens"]}
    print(f"\n{'id':5}{'tipo':7}{'views':>7}{'alcance':>9}{'envios':>8}{'salvos':>8}{'curt.':>7}{'coment.':>9}  título")
    for i, x in sorted(numeros.get("itens", {}).items(), key=lambda p: (-(p[1].get("shares") or 0), -(p[1].get("views") or 0))):
        print(f"{i:5}{x['tipo']:7}" + "".join(f"{x.get(c, '-')!s:>{t}}" for c, t in (("views", 7), ("reach", 9), ("shares", 8), ("saved", 8), ("likes", 7), ("comments", 9))) + f"  {titulos.get(i, '')}")


def main():
    numeros = ler(SAIDA, {})
    if "--ver" in sys.argv: ver(numeros); return
    agora = d.datetime.now(FUSO)
    if numeros and "--ja" not in sys.argv and (agora.hour < HORA or numeros.get("medido_em", "")[:10] == agora.date().isoformat() and numeros["medido_em"][11:13] >= str(HORA)): print("Ainda não é hora de medir."); return
    medir(ler(AQUI / "estado.json", {}), numeros, agora, os.environ["IG_USER_ID"])
    numeros["medido_em"] = agora.isoformat(timespec="minutes")
    SAIDA.write_text(json.dumps(numeros, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print("Medido:", len(numeros["itens"]), "itens com número")


if __name__ == "__main__": main()
