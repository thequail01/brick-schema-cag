"""Demonstracao: TTL de uma CAG consultado pelo que cada ponto E, nao pelo nome.

    python demo.py                              # valida, consulta e mede a prontidao
    python demo.py --brick X.ttl                # usa um Brick.ttl ja baixado
    python demo.py --ttl meu_predio.ttl         # roda tudo no SEU modelo
    python demo.py --checar-doc ../docs/MODELAGEM.md   # confere as classes citadas num texto

Quatro partes:
  1. validacao contra o Brick 1.3.0 oficial (classe ou relacao inexistente falha em silencio);
  2. a falha silenciosa ao vivo: RDF valido que nunca aparece numa consulta;
  3. consultas por classe, incluindo a armadilha do medidor dedicado;
  4. prontidao: o modelo responde as perguntas que cada metrica vai fazer?
"""
import argparse
import os
import re
import sys
import urllib.request

import rdflib
from rdflib import RDF, RDFS, Namespace

AQUI = os.path.dirname(os.path.abspath(__file__))
URL_BRICK = "https://github.com/BrickSchema/Brick/releases/download/v1.3.0/Brick.ttl"
BRICK = Namespace("https://brickschema.org/schema/Brick#")
REF = Namespace("https://brickschema.org/schema/Brick/ref#")
EXT = Namespace("urn:exemplo:ext#")
OFICIAIS = (("brick", BRICK), ("ref", REF))

PREFIXOS = """
PREFIX brick: <https://brickschema.org/schema/Brick#>
PREFIX ref:   <https://brickschema.org/schema/Brick/ref#>
PREFIX rdfs:  <http://www.w3.org/2000/01/rdf-schema#>
PREFIX ext:   <urn:exemplo:ext#>
PREFIX ex:    <urn:shopping-exemplo#>
"""


def carregar_brick(caminho):
    if not os.path.exists(caminho):
        print(f"Baixando Brick 1.3.0 de {URL_BRICK} ...")
        urllib.request.urlretrieve(URL_BRICK, caminho)
    g = rdflib.Graph()
    g.parse(caminho, format="turtle")
    return g


def curto(termo):
    s = str(termo)
    for pre, ns in (("brick:", str(BRICK)), ("ref:", str(REF)), ("ext:", str(EXT)),
                    ("ex:", "urn:shopping-exemplo#")):
        if s.startswith(ns):
            return pre + s[len(ns):]
    return s


def termos_definidos(brick):
    """Tudo que o Brick oficial declara: classes, relacoes e o vocabulario ref:."""
    return set(brick.subjects())


# --------------------------------------------------------------------------
# 1. Validacao
# --------------------------------------------------------------------------
def validar(modelo, brick):
    """Toda classe e toda relacao dos namespaces oficiais (brick:, ref:)
    precisa existir no Brick 1.3.0; toda classe ext: precisa ser subclasse
    de uma classe oficial. Sem isso, um erro de digitacao vira um ponto (ou
    uma ligacao) invisivel para sempre."""
    existe = termos_definidos(brick)
    erros = []
    for classe in sorted(set(modelo.objects(None, RDF.type))):
        if any(str(classe).startswith(str(ns)) for _, ns in OFICIAIS):
            if classe not in existe:
                erros.append(f"classe {curto(classe)} NAO existe no Brick 1.3.0")
        elif str(classe).startswith(str(EXT)):
            pais = [p for p in modelo.objects(classe, RDFS.subClassOf) if p in existe]
            if not pais:
                erros.append(f"classe {curto(classe)} sem rdfs:subClassOf de uma classe Brick real")
    for pred in sorted(set(modelo.predicates())):
        if any(str(pred).startswith(str(ns)) for _, ns in OFICIAIS) and pred not in existe:
            erros.append(f"relacao {curto(pred)} NAO existe no Brick 1.3.0")
    return erros


# --------------------------------------------------------------------------
# 2. A falha silenciosa
# --------------------------------------------------------------------------
def falha_silenciosa(brick):
    """Os dois erros que a primeira versao deste material tinha. O Turtle e
    valido, o rdflib nao reclama, e a consulta simplesmente nao acha nada."""
    ttl = PREFIXOS + """
    ex:Cobertura a brick:Roof .                                    # certo: brick:Rooftop
    ex:CAG.SP_TAG a brick:Chilled_Water_Supply_Temperature_Setpoint . # certo: brick:Supply_Chilled_Water_Temperature_Setpoint
    """
    g = rdflib.Graph()
    g.parse(data=ttl, format="turtle")
    print(f"  {len(g)} triplas lidas sem nenhum erro de parse.")
    q = PREFIXOS + """
    SELECT ?x WHERE { ?x a/rdfs:subClassOf* ?c . VALUES ?c { brick:Location brick:Setpoint } }"""
    achados = list((g + brick).query(q))
    print(f"  Consulta 'todo Location ou Setpoint' -> {len(achados)} resultado(s).")
    print("  Nada quebrou e nada aparece: por isso a validacao roda ANTES de emitir o TTL.")


# --------------------------------------------------------------------------
# 3. Consultas por classe
# --------------------------------------------------------------------------
CONSULTAS = [
    ("Saida de agua gelada de cada chiller (classe exata)", """
     SELECT ?chiller ?ponto WHERE {
       ?chiller a brick:Chiller ; brick:hasPoint ?ponto .
       ?ponto a brick:Leaving_Chilled_Water_Temperature_Sensor .
     } ORDER BY ?chiller"""),
    ("Qualquer sensor de temperatura, subindo a hierarquia (pega a extensao ext:)", """
     SELECT ?ponto ?classe WHERE {
       ?ponto a ?classe . ?classe rdfs:subClassOf* brick:Temperature_Sensor .
     } ORDER BY ?ponto"""),
    ("Potencia dos chillers -- so pontos diretos (o CH-02 SOME)", """
     SELECT ?chiller ?ponto WHERE {
       ?chiller a brick:Chiller ; brick:hasPoint ?ponto .
       ?ponto a/rdfs:subClassOf* brick:Power_Sensor .
     } ORDER BY ?chiller"""),
    ("Potencia dos chillers -- pontos diretos OU de medidor dedicado", """
     SELECT ?chiller ?ponto WHERE {
       ?chiller a brick:Chiller .
       { ?chiller brick:hasPoint ?ponto . }
       UNION
       { ?medidor brick:meters ?chiller ; brick:hasPoint ?ponto . }
       ?ponto a/rdfs:subClassOf* brick:Power_Sensor .
     } ORDER BY ?chiller"""),
    ("Onde buscar a serie de cada ponto de chiller (referencia externa oficial)", """
     SELECT ?ponto ?id WHERE {
       ?chiller a brick:Chiller ; brick:hasPoint ?ponto .
       ?ponto ref:hasExternalReference/ref:hasTimeseriesId ?id .
     } ORDER BY ?ponto LIMIT 4"""),
    ("Tudo que a bomba BAG-01 alimenta, em cadeia (so circuito de agua gelada)", """
     SELECT ?destino WHERE { ex:BAG-01 brick:feeds+ ?destino . } ORDER BY ?destino"""),
    ("Tudo que a bomba BAC-01 alimenta, em cadeia (so circuito de condensacao)", """
     SELECT ?destino WHERE { ex:BAC-01 brick:feeds+ ?destino . } ORDER BY ?destino"""),
]


def consultar(modelo, brick):
    g = modelo + brick  # o Brick entra para o rdfs:subClassOf* subir a taxonomia
    for titulo, q in CONSULTAS:
        linhas = list(g.query(PREFIXOS + q))
        print(f"\n  {titulo}  ({len(linhas)})")
        for linha in linhas:
            print("    " + "  ".join(curto(t) for t in linha))


# --------------------------------------------------------------------------
# 4. Prontidao: perguntas de competencia
# --------------------------------------------------------------------------
# Cada metrica declara de quem ela precisa (o dono) e que papeis o dono tem que
# ter. O papel e uma CLASSE: qualquer subclasse serve (Run_Status atende
# On_Off_Status). E assim que se modela a partir da pergunta, nao do ponto.
METRICAS = [
    ("Delta-T de agua gelada", BRICK.Chiller, [
        ("saida de agua gelada", BRICK.Leaving_Chilled_Water_Temperature_Sensor),
        ("entrada de agua gelada", BRICK.Entering_Chilled_Water_Temperature_Sensor)]),
    ("Approach do evaporador", BRICK.Chiller, [
        ("saida de agua gelada", BRICK.Leaving_Chilled_Water_Temperature_Sensor),
        ("saturacao na succao", EXT.Saturated_Suction_Temperature_Sensor)]),
    ("Approach do condensador", BRICK.Chiller, [
        ("saida de agua de condensacao", BRICK.Leaving_Condenser_Water_Temperature_Sensor),
        ("saturacao na condensacao", EXT.Saturated_Condensing_Temperature_Sensor)]),
    ("Potencia eletrica", BRICK.Chiller, [
        ("potencia (direta ou por medidor)", BRICK.Power_Sensor)]),
    ("Liga/desliga", BRICK.Chiller, [
        ("status liga/desliga", BRICK.On_Off_Status)]),
    ("Fator de carga", BRICK.Chiller, [
        ("% da capacidade", EXT.Percent_Capacity_Sensor)]),
    ("Carga termica do anel", BRICK.Chilled_Water_System, [
        ("vazao de agua gelada", BRICK.Chilled_Water_Flow_Sensor),
        ("temperatura de envio", BRICK.Chilled_Water_Supply_Temperature_Sensor),
        ("temperatura de retorno", BRICK.Chilled_Water_Return_Temperature_Sensor)]),
]


def pontos_de(g, dono):
    """Pontos do dono: diretos (hasPoint / isPointOf) ou de medidor dedicado."""
    pts = set(g.objects(dono, BRICK.hasPoint)) | set(g.subjects(BRICK.isPointOf, dono))
    for medidor in set(g.subjects(BRICK.meters, dono)) | set(g.objects(dono, BRICK.isMeteredBy)):
        pts |= set(g.objects(medidor, BRICK.hasPoint)) | set(g.subjects(BRICK.isPointOf, medidor))
    return pts


def classes_de(g, ponto):
    out = set()
    for c in g.objects(ponto, RDF.type):
        out |= set(g.transitive_objects(c, RDFS.subClassOf))
    return out


def instancias(g, classe):
    return sorted({s for s in g.subjects(RDF.type, None)
                   if classe in classes_de(g, s)}, key=str)


def prontidao(modelo, brick):
    g = modelo + brick
    resultado = {}
    for nome, classe_dono, papeis in METRICAS:
        print(f"\n  {nome}")
        for dono in instancias(g, classe_dono):
            tem = set().union(*[classes_de(g, p) for p in pontos_de(g, dono)] or [set()])
            falta = [f"{rot} ({curto(c)})" for rot, c in papeis if c not in tem]
            resultado[(nome, dono)] = not falta
            print(f"    {curto(dono):10s} " + ("ok" if not falta else "falta: " + "; ".join(falta)))

    # metrica composta: kW/TR da planta = carga termica do anel + potencia de TODOS os chillers dela
    print("\n  kW/TR da planta (carga do anel + potencia de cada chiller que faz parte dela)")
    for sistema in instancias(g, BRICK.Chilled_Water_System):
        chillers = [c for c in g.objects(sistema, BRICK.hasPart) if BRICK.Chiller in classes_de(g, c)]
        sem_pot = [curto(c) for c in chillers if not resultado.get(("Potencia eletrica", c))]
        carga = resultado.get(("Carga termica do anel", sistema))
        if carga and not sem_pot:
            print(f"    {curto(sistema):10s} ok ({len(chillers)} chillers)")
        else:
            motivos = ([] if carga else ["carga termica do anel"]) + [f"potencia do {c}" for c in sem_pot]
            print(f"    {curto(sistema):10s} falta: " + "; ".join(motivos))


# --------------------------------------------------------------------------
# Checagem de documento
# --------------------------------------------------------------------------
def checar_doc(caminho, brick, modelo):
    """Confere todo brick:/ref:/ext: citado num texto. Linhas com o marcador
    'errado' (exemplos propositais de erro) sao puladas."""
    existe = termos_definidos(brick)
    ext_ok = set(modelo.subjects(RDFS.subClassOf, None))
    erros, n = [], 0
    for i, linha in enumerate(open(caminho, encoding="utf-8"), 1):
        if "errado" in linha.lower():
            continue
        for pre, nome in re.findall(r"\b(brick|ref|ext):([A-Za-z][A-Za-z0-9_-]*)", linha):
            n += 1
            uri = {"brick": BRICK, "ref": REF, "ext": EXT}[pre][nome]
            if (pre == "ext" and uri not in ext_ok) or (pre != "ext" and uri not in existe):
                erros.append(f"linha {i}: {pre}:{nome}")
    print(f"{caminho}: {n} citacoes conferidas, {len(erros)} inexistente(s)")
    for e in erros:
        print("  ERRO", e)
    return erros


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--ttl", default=os.path.join(AQUI, "cag_exemplo.ttl"))
    ap.add_argument("--brick", default=os.path.join(AQUI, "Brick.ttl"),
                    help="Brick.ttl local (baixa o 1.3.0 oficial se nao existir)")
    ap.add_argument("--checar-doc", metavar="ARQUIVO",
                    help="so confere as classes citadas num texto (ex.: docs/MODELAGEM.md)")
    a = ap.parse_args()

    brick = carregar_brick(a.brick)
    modelo = rdflib.Graph()
    modelo.parse(a.ttl, format="turtle")

    if a.checar_doc:
        return 1 if checar_doc(a.checar_doc, brick, modelo) else 0

    print(f"Modelo: {len(modelo)} triplas | Brick 1.3.0: {len(brick)} triplas")

    print("\n1. Validacao contra o Brick oficial")
    erros = validar(modelo, brick)
    for e in erros:
        print("  ERRO", e)
    print("  0 erros." if not erros else f"  {len(erros)} erro(s).")

    print("\n2. A falha silenciosa")
    falha_silenciosa(brick)

    print("\n3. Consultas por classe")
    consultar(modelo, brick)

    print("\n4. Prontidao: o modelo responde as perguntas de cada metrica?")
    prontidao(modelo, brick)
    return 1 if erros else 0


if __name__ == "__main__":
    sys.exit(main())
