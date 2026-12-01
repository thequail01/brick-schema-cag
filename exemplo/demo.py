"""Demonstracao: TTL de uma CAG consultado pelo que cada ponto E, nao pelo nome.

    python demo.py                 # valida + roda as consultas
    python demo.py --brick X.ttl   # usa um Brick.ttl ja baixado

Tres partes:
  1. validacao contra o Brick 1.3.0 oficial (classe inexistente falha em silencio);
  2. a falha silenciosa ao vivo: RDF valido que nunca aparece numa consulta;
  3. consultas por classe, incluindo a armadilha do medidor dedicado.
"""
import argparse
import os
import sys
import urllib.request

import rdflib
from rdflib import RDF, RDFS, Namespace

AQUI = os.path.dirname(os.path.abspath(__file__))
URL_BRICK = "https://github.com/BrickSchema/Brick/releases/download/v1.3.0/Brick.ttl"
BRICK = Namespace("https://brickschema.org/schema/Brick#")
EXT = Namespace("urn:exemplo:ext#")

PREFIXOS = """
PREFIX brick: <https://brickschema.org/schema/Brick#>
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


def nome(uri):
    return str(uri).split("#")[-1]


# --------------------------------------------------------------------------
# 1. Validacao
# --------------------------------------------------------------------------
def validar(modelo, brick):
    """Toda classe brick: usada precisa existir no Brick oficial; toda classe
    ext: precisa ser declarada como subclasse de uma classe brick: real.
    Sem isso, um erro de digitacao vira um ponto invisivel para sempre."""
    existe = {s for s in brick.subjects(RDF.type, None)} | set(brick.subjects(RDFS.subClassOf, None))
    erros = []
    for classe in sorted(set(modelo.objects(None, RDF.type))):
        if str(classe).startswith(str(BRICK)):
            if classe not in existe:
                erros.append(f"classe brick:{nome(classe)} NAO existe no Brick 1.3.0")
        elif str(classe).startswith(str(EXT)):
            pais = [p for p in modelo.objects(classe, RDFS.subClassOf) if p in existe]
            if not pais:
                erros.append(f"classe ext:{nome(classe)} sem rdfs:subClassOf de uma classe Brick real")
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
    ("Tudo que a bomba BAG-01 alimenta, em cadeia", """
     SELECT ?destino WHERE { ex:BAG-01 brick:feeds+ ?destino . }"""),
]


def curto(termo):
    s = str(termo)
    for pre, ns in (("brick:", str(BRICK)), ("ext:", str(EXT)), ("ex:", "urn:shopping-exemplo#")):
        if s.startswith(ns):
            return pre + s[len(ns):]
    return s


def consultar(modelo, brick):
    g = modelo + brick  # o Brick entra para o rdfs:subClassOf* subir a taxonomia
    for titulo, q in CONSULTAS:
        linhas = list(g.query(PREFIXOS + q))
        print(f"\n  {titulo}  ({len(linhas)})")
        for linha in linhas:
            print("    " + "  ".join(curto(t) for t in linha))


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--ttl", default=os.path.join(AQUI, "cag_exemplo.ttl"))
    ap.add_argument("--brick", default=os.path.join(AQUI, "Brick.ttl"),
                    help="Brick.ttl local (baixa o 1.3.0 oficial se nao existir)")
    a = ap.parse_args()

    brick = carregar_brick(a.brick)
    modelo = rdflib.Graph()
    modelo.parse(a.ttl, format="turtle")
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
    return 1 if erros else 0


if __name__ == "__main__":
    sys.exit(main())
