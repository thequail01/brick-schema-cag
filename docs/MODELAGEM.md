# Guia de modelagem: como estruturar um TTL com Brick Schema

Este guia é para duas pessoas: quem é de dados e nunca viu uma central de água gelada, e quem é de HVAC e nunca
viu RDF. O exemplo é de climatização, mas a receita, as decisões e os antipadrões valem para qualquer domínio em
que se modela equipamento, sensor e série temporal (veja [Fora de edificações](#fora-de-edificações)).

Todas as classes citadas aqui são conferidas automaticamente contra o Brick 1.3.0 oficial:

```bash
python exemplo/demo.py --checar-doc docs/MODELAGEM.md
```

---

## Em 30 segundos: o mínimo de HVAC e de RDF

| termo | o que é |
|---|---|
| **BMS** | sistema de automação predial: lê sensores, comanda equipamentos e guarda o histórico de cada **ponto** |
| **ponto** | uma grandeza lida ou escrita no BMS: uma temperatura, um status, um comando |
| **CAG** | central de água gelada: resfria água e a distribui pelo prédio para o ar condicionado |
| **chiller** | a máquina que resfria a água; o maior consumidor de energia da CAG |
| **anel** | a tubulação que leva a água gelada da CAG ao prédio (envio) e de volta (retorno) |
| **torre de resfriamento** | joga para fora o calor retirado pelo chiller, pela água de condensação |
| **ΔT** | diferença entre a água que entra e a que sai; com a vazão, dá a carga térmica |
| **approach** | o quão perto da temperatura de saturação do refrigerante a água chega; sobe quando há sujeira ou falha |
| **kW/TR** | eficiência da planta: energia elétrica gasta por unidade de frio entregue (quanto menor, melhor) |
| **tripla** | a unidade do RDF: *sujeito, predicado, objeto*, por exemplo `ex:CH-01 brick:feeds ex:TR-01` |
| **TTL (Turtle)** | o formato de texto em que as triplas são escritas |

---

## A receita

### Passo 0: escreva as perguntas antes de modelar

Antes de abrir o export do BMS, liste o que as métricas vão **perguntar** ao grafo. Em engenharia de ontologias
isso se chama *perguntas de competência*. O modelo está pronto quando todas respondem, e não quando os 500 pontos
estão catalogados.

| métrica | pergunta ao grafo | o que o dono precisa ter |
|---|---|---|
| ΔT do chiller | quais as temperaturas de entrada e saída de água gelada de cada chiller? | `brick:Entering_Chilled_Water_Temperature_Sensor` + `brick:Leaving_Chilled_Water_Temperature_Sensor` |
| approach do evaporador | saída de água gelada e saturação na sucção? | `brick:Leaving_Chilled_Water_Temperature_Sensor` + `ext:Saturated_Suction_Temperature_Sensor` |
| potência do chiller | onde está o kW de cada chiller? | `brick:Power_Sensor` no chiller **ou** num medidor que `brick:meters` o chiller |
| liga/desliga | o chiller está ligado? | qualquer subclasse de `brick:On_Off_Status` |
| carga térmica do anel | vazão, envio e retorno da CAG? | `brick:Chilled_Water_Flow_Sensor` + `brick:Chilled_Water_Supply_Temperature_Sensor` + `brick:Chilled_Water_Return_Temperature_Sensor` |
| kW/TR da planta | carga do anel e potência de **todos** os chillers que fazem parte dela? | as duas linhas acima, para cada chiller ligado por `brick:hasPart` |

A parte 4 do `demo.py` faz exatamente isso: roda as perguntas e mostra, por equipamento, o que falta. No exemplo,
o CH-02 não tem as temperaturas de saturação, então o approach dele não é calculável, e o relatório diz isso em vez
de inventar um número.

### Passo 1: locais e sistemas

Comece pelo esqueleto: onde as coisas estão e a que sistema pertencem.

```turtle
ex:Shopping a brick:Building ;
    brick:hasPart ex:Casa_de_Maquinas .
ex:Casa_de_Maquinas a brick:Mechanical_Room .
ex:CAG a brick:Chilled_Water_System ;
    brick:hasPart ex:CH-01, ex:CH-02, ex:BAG-01 .
```

### Passo 2: equipamentos e topologia

Ligue os equipamentos pelo que eles fazem fisicamente: `brick:hasPart` (composição), `brick:feeds` (o fluxo de
água ou energia) e `brick:meters` (quem mede quem).

```turtle
ex:CH-01 a brick:Chiller ; brick:hasPart ex:CH-01-EVAP, ex:CH-01-COND .
ex:CH-01-EVAP a ext:Evaporator .     # lado da água gelada
ex:CH-01-COND a brick:Condenser .    # lado da água de condensação

ex:BAG-01 brick:feeds ex:CH-01-EVAP .  ex:CH-01-EVAP brick:feeds ex:AHU-01 .   # água gelada
ex:BAC-01 brick:feeds ex:CH-01-COND .  ex:CH-01-COND brick:feeds ex:TR-01 .    # condensação

ex:MED-CH-02 a brick:Electrical_Meter ; brick:meters ex:CH-02 .
```

**Por que o chiller tem duas partes:** ele está em dois circuitos de água que não se misturam. O `brick:feeds` diz
que "algum fluido passa", mas não diz qual. Com o chiller como um nó só, a pergunta "o que a bomba de água gelada
alimenta?" entraria pela água gelada e sairia na torre de resfriamento. Com evaporador e condensador separados, cada
circuito fecha sobre si mesmo.

O **medidor dedicado é um equipamento à parte**, e o kW medido é ponto dele, não do chiller. Quem procura só os
pontos do chiller não acha a potência. A consulta precisa somar os donos: o equipamento e os medidores dele.

### Passo 3: pontos, com um dono, uma classe, uma unidade e uma referência

```turtle
ex:CH-01.LCHWT a brick:Leaving_Chilled_Water_Temperature_Sensor ;
    brick:hasUnit unit:DEG_C ;
    brick:isPointOf ex:CH-01 ;
    ref:hasExternalReference [
        a ref:TimeseriesReference ;
        ref:hasTimeseriesId "SHOPEX:NAE-01/N2-1.CH-01.LCHWT" ;
        ref:storedAt "urn:exemplo:banco-series"^^xsd:anyURI
    ] .
```

- **Um dono:** o equipamento de **processo** (chiller, bomba, anel), nunca o controlador que transporta o dado. O
  caminho de rede fica só na referência externa.
- **Uma classe:** a mais específica que você consegue **sustentar**. Se não sabe, deixe sem classe. Ponto sem classe
  fica fora do grafo e vira a fila de revisão; um `brick:Sensor` genérico só para preencher a célula esconde a
  pendência e não resolve nada.
- **Uma unidade:** do vocabulário QUDT (`unit:DEG_C`, `unit:KiloW`, `unit:M3-PER-HR`).
- **Uma referência:** use o vocabulário oficial `ref:` do Brick, e não uma propriedade inventada. O valor da série
  **não** mora no grafo: o grafo diz o que o ponto é e onde buscar.

### Passo 4: quando o Brick não tem a classe

- **Crie uma extensão no seu namespace, como subclasse de uma classe oficial.** O Brick 1.3 não tem temperatura de
  saturação de refrigerante, então ela entra como `ext:Saturated_Suction_Temperature_Sensor rdfs:subClassOf
  brick:Temperature_Sensor`. Toda consulta por temperatura continua achando o ponto. O mesmo vale para o evaporador:
  `ext:Evaporator rdfs:subClassOf brick:Heat_Exchanger`.
- **Nunca invente nome dentro de `brick:`.** É RDF válido, não dá erro e nunca aparece numa consulta.
- **Mantenha um registro fechado das extensões.** Uma classe nova só passa pela validação se estiver na lista. Sem
  isso, cada pessoa cria a sua variação do mesmo conceito.
- **Quando a ontologia é ambígua, decida e documente.** O Brick 1.3 tem `brick:Capacity_Sensor`, mas sem definição.
  Para "% da capacidade em uso" do chiller, o exemplo usa `ext:Percent_Capacity_Sensor`, com um comentário no TTL
  explicando o porquê. A decisão pode ser revista, mas não fica implícita.
- **Mesma unidade não é mesmo significado.** "% de carga do chiller" e "% de carga do tanque de água gelada" são
  porcentagens, mas misturá-las numa classe faria um tanque cheio parecer um chiller a plena carga.

### Passo 5: valide e meça a prontidão

```bash
python exemplo/demo.py --ttl seu_modelo.ttl
```

1. **Validação:** toda classe e relação dos namespaces `brick:` e `ref:` precisa existir no Brick 1.3.0. Zero erros
   é obrigatório.
2. **Prontidão:** para cada métrica, o que cada equipamento tem e o que falta. As lacunas são o inventário real de
   instrumentação, não um problema a esconder.

---

## Convenção de nomes (URIs)

- **Estáveis e de processo:** `ex:CH-01`, `ex:CAG`, `ex:CH-01.LCHWT`. O nome sobrevive à troca do controlador.
- **Sem caminho de rede no nome:** o endereço do BMS muda quando o integrador reorganiza a rede; ele vai na
  referência externa.
- **Não deduza o que não está escrito:** um controlador chamado `NAE-01` não significa "central 1". Número de
  planta, dono e classe são fatos confirmados por alguém, não inferidos de um padrão de nome.

---

## Tabela de classes comuns de uma CAG

| o que o ponto mede | classe Brick | dono típico | cuidado |
|---|---|---|---|
| água gelada saindo do chiller | `brick:Leaving_Chilled_Water_Temperature_Sensor` | chiller | `Leaving`/`Entering` são relativos ao dono |
| água gelada entrando no chiller | `brick:Entering_Chilled_Water_Temperature_Sensor` | chiller | com a saída, dá o ΔT do chiller |
| envio de água gelada para o prédio | `brick:Chilled_Water_Supply_Temperature_Sensor` | sistema (anel) | convenção adotada: `Supply`/`Return` no anel, `Leaving`/`Entering` no equipamento |
| retorno de água gelada do prédio | `brick:Chilled_Water_Return_Temperature_Sensor` | sistema (anel) | |
| setpoint de envio | `brick:Supply_Chilled_Water_Temperature_Setpoint` | sistema ou chiller | ordem dos termos diferente da do sensor |
| água de condensação saindo do chiller | `brick:Leaving_Condenser_Water_Temperature_Sensor` | chiller | na torre, a mesma água é `Entering` |
| água de condensação entrando no chiller | `brick:Entering_Condenser_Water_Temperature_Sensor` | chiller | |
| envio de água de condensação | `brick:Supply_Condenser_Water_Temperature_Sensor` | sistema de condensação | ordem dos termos invertida (ver armadilhas) |
| vazão de água gelada | `brick:Chilled_Water_Flow_Sensor` | sistema (anel) | confira a unidade: m³/h e l/s diferem por 3,6× |
| pressão diferencial do anel | `brick:Chilled_Water_Differential_Pressure_Sensor` | sistema (anel) | |
| status ligado/desligado | `brick:Run_Status` (subclasse de `brick:On_Off_Status`) | equipamento | status é leitura |
| comando liga/desliga | `brick:Start_Stop_Command` | equipamento | comando é escrita; não serve como prova de operação |
| habilitação para operar | `brick:Run_Enable_Command` | equipamento | permissão ≠ status |
| alarme geral | `brick:Alarm` | equipamento | genérico é legítimo quando o ponto **é** genérico |
| potência ativa | `brick:Electric_Power_Sensor` | equipamento ou medidor | valor instantâneo: agrega por **média** |
| energia acumulada | `brick:Electric_Energy_Sensor` | medidor | totalizador: agrega por **delta**; a média dele é um número plausível e falso |
| frequência do inversor | `brick:Frequency_Sensor` | bomba, ventilador da torre | |
| corrente | `brick:Load_Current_Sensor` | equipamento | |
| medidor de energia | `brick:Electrical_Meter` | equipamento próprio | liga ao medido por `brick:meters` |
| evaporador do chiller | `ext:Evaporator` | parte do chiller | o Brick 1.3 tem `brick:Condenser`, mas não tem evaporador |
| condensador do chiller | `brick:Condenser` | parte do chiller | é ele, e não o chiller, que alimenta a torre |
| % da capacidade em uso | `ext:Percent_Capacity_Sensor` | chiller | decisão documentada no Passo 4 |
| saturação na sucção / condensação | `ext:Saturated_Suction_Temperature_Sensor` / `ext:Saturated_Condensing_Temperature_Sensor` | chiller | o Brick 1.3 não tem |
| temperatura externa | `brick:Outside_Air_Temperature_Sensor` | prédio | se o BMS não mede, vem de API climática; registre a origem |

### Armadilhas de vocabulário

- **A ordem dos termos não é uniforme.** Não deduza um nome por analogia: consulte a ontologia.
  - Sensor de água gelada: `brick:Chilled_Water_Supply_Temperature_Sensor`.
  - Setpoint de água gelada: `brick:Supply_Chilled_Water_Temperature_Setpoint`.
  - Errado: `Chilled_Water_Supply_Temperature_Setpoint` não existe.
  - Condensação: `brick:Supply_Condenser_Water_Temperature_Sensor`.
  - Errado: `Condenser_Water_Supply_Temperature_Sensor` não existe.
- **`Entering`/`Leaving` dependem de quem é o dono.** A água fria que sai da torre (`Leaving` na torre) é a que entra
  no condensador do chiller (`Entering` no chiller). O mesmo sensor atribuído ao dono errado inverte o sinal do
  approach.
- **`feeds` não diz o fluido.** Equipamento que está em dois circuitos (chiller, trocador de calor) é modelado por
  partes, uma por circuito. Senão, uma consulta em cadeia atravessa de um circuito para o outro.
- **Locais também têm armadilhas.** Errado: `Roof` não existe; o certo é `brick:Rooftop`.

---

## Antipadrões

| antipadrão | por que é ruim |
|---|---|
| classificar pontos por regex ou prioridade de palavras | o mesmo tipo de erro volta a cada prédio novo; a decisão semântica é de uma pessoa, ou de um LLM com revisão |
| preencher a classe com `brick:Sensor` ou `brick:Point` "para não ficar vazio" | passa na validação, esconde a pendência e nenhuma métrica usa o ponto |
| inventar classe ou relação dentro de `brick:` | RDF válido que nunca aparece numa consulta |
| ligar o ponto ao controlador | rede não é processo; a métrica procura pelo chiller |
| editar o TTL à mão | o grafo diverge da fonte; gere de novo a partir da tabela |
| ler o TTL de volta para a tabela | cria um ciclo em que ninguém sabe qual lado é a verdade |
| escolher a agregação à parte da classe | média de totalizador, soma de temperatura |
| média de razões em indicador de eficiência | uma hora de carga baixa infla o resultado (ver o README) |

---

## Fluxo recomendado num projeto real

1. Exportar a lista de pontos do BMS.
2. Manter **duas tabelas curadas por prédio**, uma de ativos (equipamentos, sistemas, topologia) e outra de pontos
   (dono, classe, referência). Elas são a fonte de verdade.
3. Um gerador transforma as tabelas em TTL e **recusa** emitir se a validação falhar.
4. As métricas consultam o TTL por classe e buscam as séries pela referência externa.

O que é mecânico (ler o export, montar URI, validar classe) é código. O que é semântico (a que equipamento o ponto
pertence, qual a classe dele) é decisão registrada na tabela, revisável e com o porquê.

---

## Fora de edificações

O Brick é específico para edificações, mas as decisões deste guia valem para qualquer grafo de equipamentos e
sensores, como uma linha de produção, uma frota ou uma rede de lojas:

1. **Perguntas antes dos dados.** O modelo existe para responder perguntas; comece por elas.
2. **Separe o que é, onde está e quanto vale.** Classe no grafo, referência externa, valor no banco de séries.
3. **Tabela curada como fonte de verdade, grafo derivado.** Nunca o contrário, nunca os dois ao mesmo tempo.
4. **Valide contra o vocabulário oficial antes de publicar.** O pior erro é o que não dá erro.
5. **Estenda no seu namespace, como subclasse do oficial, com registro fechado.**
6. **Automatize o mecânico, nunca o semântico.**

Ontologias equivalentes para outros contextos: **SOSA/SSN** (W3C, sensores e observações), **SAREF** (ETSI,
dispositivos IoT) e **QUDT** (unidades, já usado aqui).
