# Brick Schema na prática: o grafo semântico de uma central de água gelada

**[▶ Explorar o grafo interativo](https://thequail01.github.io/brick-schema-cag/)**: clique nos nós, alterne para
a visão por classe e rode consultas no navegador, sem instalar nada.

Este repositório é uma reconstrução didática, com **dados sintéticos**, de uma camada semântica que construí para
padronizar dados de automação predial (BMS) de várias edificações comerciais com integradores diferentes. O
objetivo é que qualquer pessoa consiga entender, rodar e questionar as decisões de modelagem.

**Quer estruturar o seu próprio TTL?** Comece pelo **[guia de modelagem](docs/MODELAGEM.md)**: perguntas antes dos
pontos, a receita passo a passo, uma tabela de classes comuns de uma CAG e os antipadrões. As lições valem também
fora de edificações.

---

## O problema

Cada integrador nomeia os pontos do BMS de um jeito. A temperatura de saída de água gelada de um chiller pode
aparecer como `LCHWT`, `GENUNIT_COOL_LWT`, `TAG-SAI-CH1` ou `AV-4`. Uma métrica escrita pelo nome do ponto funciona
num prédio e quebra no seguinte, e cada prédio novo vira um projeto novo.

## A ideia

Separar três coisas que costumam vir misturadas:

| | Onde mora | Exemplo |
|---|---|---|
| **O que o ponto é** | classe [Brick Schema](https://brickschema.org) no grafo (TTL) | `brick:Leaving_Chilled_Water_Temperature_Sensor` |
| **Onde buscar** | referência externa oficial do Brick (`ref:hasTimeseriesId`) | `SHOPEX:NAE-01/N2-1.CH-01.LCHWT` |
| **O valor** | banco de séries temporais (15 min) | `6,8 °C` |

Com isso, as métricas deixam de procurar pelo nome e perguntam pela classe, e a mesma consulta serve para
qualquer prédio:

```sparql
SELECT ?chiller ?ponto WHERE {
  ?chiller a brick:Chiller ; brick:hasPoint ?ponto .
  ?ponto a brick:Leaving_Chilled_Water_Temperature_Sensor .
}
```

## Arquitetura

```mermaid
flowchart LR
  A[Export do BMS<br/>por prédio] --> B[Catálogo curado<br/>ativos + pontos<br/>CSV = fonte de verdade]
  B --> C{Gerador<br/>valida contra<br/>Brick 1.3.0 oficial}
  C -->|0 erros| D[(Grafo TTL<br/>derivado)]
  C -->|classe inexistente| X[Erro: não emite]
  A2[API do BMS] --> E[(Séries 15 min<br/>banco por prédio)]
  D -->|SPARQL por classe| F[Métricas e<br/>relatórios]
  E --> F
```

---

## Decisões de projeto (e o porquê de cada uma)

**1. O mecânico vira código; o semântico é decisão.**
Parsear endereço, montar URI e validar classe são tarefas automatizadas. Decidir a qual equipamento um ponto
pertence, e qual é a classe dele, cabe a uma pessoa ou a um LLM com revisão, nunca a regra ou regex. A primeira
versão do projeto tentava adivinhar com regex e prioridades, e o mesmo tipo de erro voltava a cada prédio novo.

**2. A tabela é a fonte de verdade; o grafo é derivado.**
Dois catálogos curados por prédio (ativos e pontos) geram o TTL. O TTL nunca é editado à mão nem realimenta os
catálogos, o que elimina ciclos e divergência entre as duas representações.

**3. Classe inexistente é falha silenciosa, por isso a validação vem antes.**
`ex:X a brick:Roof` (errado) é Turtle válido e o rdflib não reclama, mas a classe não existe no Brick (o nome certo é
`brick:Rooftop`). O ponto nunca aparece numa consulta, e nada avisa. Aconteceu neste próprio material: a primeira
versão do grafo interativo tinha duas classes inexistentes, e o validador do `demo.py` pegou as duas.

**4. Extensão própria, nunca dentro do namespace oficial.**
O Brick 1.3 não tem classe para temperatura de saturação de refrigerante. Ela entra como
`ext:Saturated_Suction_Temperature_Sensor rdfs:subClassOf brick:Temperature_Sensor`. Como é subclasse de uma classe
oficial, toda consulta por `Temperature_Sensor` também a encontra.

**5. Rede não é processo.**
O caminho de rede do ponto (controlador, barramento) fica só no endereço. A relação semântica aponta sempre para o
equipamento de processo, como o chiller ou a bomba, e nunca para o controlador que transporta o dado.

**6. Medidor dedicado é equipamento, não ponto do chiller.**
Quando o kW de um chiller vem de um medidor separado, o ponto pertence ao medidor (`brick:meters`). Uma consulta
que olha só os pontos do chiller não acha a potência dele. A aba *Consulta* da página interativa mostra o CH-02
sumindo e voltando.

**7. A agregação deriva da classe.**
A regra para reamostrar em 15 min (média, último valor, delta de totalizador, categoria) é calculada a partir da
classe, nunca escolhida à parte. A média de um totalizador de energia é um número plausível e falso.

**8. O vocabulário tem armadilhas, e é preciso consultar a ontologia em vez de deduzir.**
- `Entering`/`Leaving` são relativos ao equipamento dono: a mesma água é `Leaving` na torre e `Entering` no
  chiller. Atribuir o ponto ao equipamento errado inverte o sinal do *approach*.
- A ordem dos termos não é uniforme: água gelada é `Chilled_Water_Supply_Temperature_Sensor`, mas o setpoint é
  `Supply_Chilled_Water_Temperature_Setpoint`.

**9. Equipamento em dois circuitos se modela por partes.**
O `brick:feeds` diz que algum fluido passa, mas não diz qual. O chiller está no circuito de água gelada e no de
condensação, então entra como evaporador + condensador. Com o chiller como um nó só, "o que a bomba de água gelada
alimenta, em cadeia?" respondia "a torre de resfriamento", o que é fisicamente falso. O erro estava na primeira
versão deste material e apareceu olhando o grafo, não lendo o TTL.

## Métricas: invariantes travadas antes da primeira fórmula

1. **Razão de somas, nunca média de razões.** Eficiência (kW/TR) do período = Σ kWh ÷ Σ TR·h.
2. **Validade explícita.** Intervalos reprovados saem do numerador **e** do denominador.
3. **Cobertura propagada** junto do valor, como critério de corte.
4. **Unidades normalizadas na fronteira.** A camada de métricas nunca conhece a unidade de campo.

Por que o item 1 importa, com três horas sintéticas de operação:

| hora | kWh | TR·h | kW/TR da hora |
|---|---|---|---|
| 1 | 100 | 200 | 0,50 |
| 2 | 30 | 20 | 1,50 (carga baixa) |
| 3 | 90 | 180 | 0,50 |
| **média das razões** | | | **0,83** |
| **razão das somas** | **220** | **400** | **0,55** |

Uma única hora de carga baixa infla a média das razões em 51%. A razão das somas pondera cada hora pela energia
térmica que ela de fato entregou.

---

## Rodar localmente

```bash
pip install -r exemplo/requirements.txt
python exemplo/demo.py                          # baixa o Brick 1.3.0 oficial na primeira execução
python exemplo/demo.py --ttl seu_modelo.ttl      # roda validação e prontidão no SEU modelo
python exemplo/demo.py --checar-doc docs/MODELAGEM.md   # confere toda classe citada num texto
```

Saída (resumida):

```
1. Validacao contra o Brick oficial
  0 erros.

2. A falha silenciosa
  2 triplas lidas sem nenhum erro de parse.
  Consulta 'todo Location ou Setpoint' -> 0 resultado(s).

3. Consultas por classe
  Potencia dos chillers -- so pontos diretos (o CH-02 SOME)  (1)
    ex:CH-01  ex:CH-01.KW
  Potencia dos chillers -- pontos diretos OU de medidor dedicado  (2)
    ex:CH-01  ex:CH-01.KW
    ex:CH-02  ex:MED-CH-02.KW

4. Prontidao: o modelo responde as perguntas de cada metrica?
  Approach do evaporador
    ex:CH-01   ok
    ex:CH-02   falta: saturacao na succao (ext:Saturated_Suction_Temperature_Sensor)
  kW/TR da planta (carga do anel + potencia de cada chiller que faz parte dela)
    ex:CAG     ok (2 chillers)
```

A parte 4 é a ideia central do [guia](docs/MODELAGEM.md): o modelo está pronto quando responde às perguntas das
métricas, não quando todos os pontos foram catalogados. O que falta vira inventário de instrumentação, não um
número inventado.

## Estrutura

```
docs/MODELAGEM.md        guia de modelagem: receita, convenções, tabela de classes, antipadrões
docs/index.html          grafo interativo (HTML único, sem dependências; publicado via GitHub Pages)
exemplo/cag_exemplo.ttl  TTL sintético de uma CAG: 2 chillers, bombas, torre, medidor dedicado
exemplo/demo.py          validação contra o Brick oficial, consultas por classe e prontidão das métricas
```

## O que não está aqui

Dados de clientes, endereços reais e o código de produção ficam no ambiente de trabalho. Este repositório recria
os conceitos do zero, com um prédio fictício, para que possam ser estudados e discutidos abertamente.

## Ferramentas

Python · rdflib · RDF/Turtle · SPARQL · Brick Schema 1.3.0 · QUDT (unidades) · desenvolvido em par com um agente de
IA de programação (Claude Code), com a decisão semântica sempre revisada por humano.

## Referências

- Brick Schema: <https://brickschema.org> · release 1.3.0: <https://github.com/BrickSchema/Brick/releases/tag/v1.3.0>
- QUDT, unidades: <https://qudt.org>

## Licença

[MIT](LICENSE) © 2026 João Cavalcanti, para o conteúdo próprio deste repositório. Pode usar e adaptar, mantendo o
aviso de autoria. O Brick Schema (BSD-3-Clause) e o QUDT (CC BY 4.0) seguem sob as licenças originais: ver
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). O material é fornecido como
está, sem garantia: é didático e não substitui projeto ou comissionamento de um sistema real.
