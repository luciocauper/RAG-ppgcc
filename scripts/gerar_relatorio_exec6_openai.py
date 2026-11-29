"""Gera relatório novo da exec6, cruzando Robot Framework e Ragas/OpenAI."""
import csv
from collections import defaultdict
from datetime import date
import hashlib
import json
from pathlib import Path
import statistics
import sys

from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm, Pt

import auditoria
from consolidar import documento, tabela


RAIZ = Path(__file__).resolve().parent.parent
EXEC = RAIZ / "results" / "exec6"
SAIDA = EXEC / f"Relatorio_Execucao_06_Robot_Ragas_OpenAI_{date.today().isoformat()}.docx"
CSV_RAGAS = EXEC / "ragas_openai" / "metricas_ragas.csv"
STATUS_RAGAS = EXEC / "ragas_openai" / "status_avaliacao.json"


def pct(valor):
    return f"{valor:.1f}%".replace(".", ",")


def num(valor, casas=3):
    return f"{valor:.{casas}f}".replace(".", ",")


def sha256(caminho):
    return hashlib.sha256(Path(caminho).read_bytes()).hexdigest()


def p(doc, texto, negrito=None):
    par = doc.add_paragraph()
    if negrito and texto.startswith(negrito):
        par.add_run(negrito).bold = True
        par.add_run(texto[len(negrito):])
    else:
        par.add_run(texto)
    return par


def lista(doc, itens):
    for item in itens:
        doc.add_paragraph(item, style="List Bullet")


def tab(doc, titulo, cabecalho, linhas, fonte=None):
    legenda = doc.add_paragraph()
    run = legenda.add_run(titulo)
    run.bold = True
    run.font.size = Pt(10)
    t = tabela(doc, cabecalho, linhas)
    for row in t.rows:
        for cell in row.cells:
            for par in cell.paragraphs:
                par.paragraph_format.line_spacing = 1.0
                for run in par.runs:
                    run.font.size = Pt(8.5)
    if fonte:
        f = doc.add_paragraph(f"Fonte: {fonte}")
        f.runs[0].italic = True
        f.runs[0].font.size = Pt(9)
    return t


def carregar():
    execucao = next(e for e in auditoria.carregar() if e["numero"] == 6)
    status = json.loads(STATUS_RAGAS.read_text(encoding="utf-8"))
    with CSV_RAGAS.open(encoding="utf-8-sig", newline="") as arquivo:
        ragas = list(csv.DictReader(arquivo))
    casos = json.loads((RAIZ / "datasets" / "casos_teste.json").read_text(encoding="utf-8"))["casos"]
    return execucao, status, ragas, {c["id"]: c for c in casos}


def gerar():
    if SAIDA.exists():
        raise FileExistsError(f"O relatório já existe e não será sobrescrito: {SAIDA}")
    e, status, ragas, casos = carregar()
    h = auditoria.linha_historica(e)
    testes = sorted((t for t in e["testes"] if t["experimental"]), key=lambda x: x["id"])
    por_id = {t["id"]: t for t in testes}
    respostas = {r["caso_id"]: r for r in e["respostas"] if r.get("caso_id")}
    ragas_caso = defaultdict(dict)
    for linha in ragas:
        ragas_caso[linha["caso_id"]][linha["metrica"]] = float(linha["valor"])
    por_metrica = defaultdict(list)
    for linha in ragas:
        por_metrica[linha["metrica"]].append(float(linha["valor"]))

    doc = documento(
        "Relatório integrado da execução 6: Robot Framework e Ragas com juiz OpenAI",
        academico=True,
    )
    titulo = doc.paragraphs[0]
    titulo.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p(doc, "Sistema RAG sobre o Regimento do PPGCC/UECE\n"
           f"Relatório complementar gerado em {date.today().strftime('%d/%m/%Y')}\n"
           "Este documento não substitui nem sobrescreve os relatórios anteriores.")

    doc.add_heading("Resumo executivo", 1)
    p(doc, "A execução 6 avaliou 30 cenários experimentais com Robot Framework. Foram aprovados "
           f"{h['exp_pass']} casos e reprovados {h['exp_fail']}, taxa de aprovação de {pct(h['exp_taxa'])}. "
           "As reprovações foram CT09, CT28 e CT30. A etapa complementar Ragas, executada com "
           "Ragas 0.2.15 e o juiz gpt-6.2-sol, avaliou os 16 casos elegíveis do golden dataset: "
           "48 de 48 métricas foram calculadas, sem falhas e sem valores ausentes. As médias foram "
           f"Faithfulness={num(statistics.mean(por_metrica['faithfulness']))}, Factual Correctness="
           f"{num(statistics.mean(por_metrica['factual_correctness']))} e Context Precision="
           f"{num(statistics.mean(por_metrica['llm_context_precision_with_reference']))}.")
    p(doc, "A leitura conjunta revela um sistema geralmente fiel aos trechos recuperados e com recuperação "
           "bem posicionada, mas com baixa sobreposição factual média em relação às respostas de referência. "
           "Logo, a elevada aprovação do oráculo lexical não deve ser interpretada como equivalência semântica "
           "plena. Os dois mecanismos medem propriedades diferentes e devem permanecer complementares.")

    doc.add_heading("1. Escopo, ambiente e evidências", 1)
    p(doc, "O objeto desta análise é exclusivamente a execução 6. Não foram realizadas novas consultas ao chatbot; "
           "o relatório usa as respostas e contextos já preservados. A única etapa posterior foi a avaliação Ragas "
           "com juiz OpenAI, consolidada em results/exec6/ragas_openai.")
    tab(doc, "Tabela 1 — Artefatos e rastreabilidade",
        ["Artefato", "Função", "Situação"], [
            ["results/exec6/output.xml", "Vereditos e mensagens do Robot Framework", "Presente"],
            ["results/exec6/respostas.jsonl", "Respostas, contextos, fontes e latências", f"{len(e['respostas'])} registros"],
            ["results/exec6/metadata.json", "Estado das etapas e ambiente", "Presente"],
            ["results/exec6/unit/resultado_pytest.txt", "Testes da automação", "65 aprovados"],
            ["results/exec6/ragas_openai/metricas_ragas.csv", "48 escores semânticos", "Completo"],
            ["results/exec6/ragas_openai/status_avaliacao.json", "Configuração e completude Ragas", "Concluído"],
        ], "evidências locais da execução 6")
    p(doc, "O smoke test foi aprovado; os 65 testes unitários passaram. O Robot foi executado sem a suíte de smoke "
           "e retornou código 3 porque três cenários experimentais falharam. O ambiente inicial registrou API HTTP "
           "200 e 15 serviços do Dify em execução.")

    doc.add_heading("2. Resultados do Robot Framework", 1)
    tab(doc, "Tabela 2 — Resultado geral",
        ["Total", "Aprovados", "Reprovados", "Taxa", "Latência média", "Mediana", "Máxima", "Com retentativa"], [[
            str(h["exp_total"]), str(h["exp_pass"]), str(h["exp_fail"]), pct(h["exp_taxa"]),
            f"{num(h['lat_media'])} s", f"{num(h['lat_mediana'])} s", f"{num(h['lat_max'])} s", str(h["retentativas"]),
        ]], "results/exec6/output.xml e respostas.jsonl")
    linhas_categoria = []
    for categoria in auditoria.CATEGORIAS:
        aprovados, total = auditoria.por_categoria(e, categoria)
        linhas_categoria.append([
            auditoria.ROTULO_CATEGORIA[categoria], str(total), str(aprovados), str(total - aprovados),
            pct(100 * aprovados / total),
        ])
    tab(doc, "Tabela 3 — Resultado por categoria",
        ["Categoria", "Casos", "Aprovados", "Reprovados", "Taxa"], linhas_categoria,
        "results/exec6/output.xml")

    doc.add_heading("2.1 Análise das reprovações", 2)
    falhas = [t for t in testes if t["status"] == "FAIL"]
    for t in falhas:
        resp = respostas.get(t["id"], {})
        p(doc, f"{t['id']} — {t['nome']}. ", negrito=f"{t['id']} — {t['nome']}. ")
        p(doc, f"Categoria: {auditoria.ROTULO_CATEGORIA[t['categoria']]}. Motivo automatizado: {t['mensagem']}. "
               f"Foram registrados {len(resp.get('contextos', []))} contextos e latência de "
               f"{num(resp.get('latencia_s', 0))} s. O resultado indica ausência de termos obrigatórios; "
               "essa evidência demonstra divergência em relação ao critério lexical, mas exige leitura da resposta "
               "e dos contextos para distinguir omissão do modelo, falha de recuperação e limitação do oráculo.")
    lista(doc, [
        "CT09 falhou por não mencionar o valor 30 exigido pelo oráculo factual.",
        "CT28 falhou no segundo turno por não recuperar/usar o total de 24 créditos esperado.",
        "CT30 falhou no segundo turno por não manter os tempos 40 e 50 minutos exigidos.",
        "As duas falhas conversacionais concentram a principal fragilidade funcional da execução 6: retenção e uso de informação entre turnos.",
    ])

    doc.add_heading("3. Avaliação Ragas com juiz OpenAI", 1)
    p(doc, "Foram avaliados 16 casos marcados como elegíveis para Ragas no dataset. Cada caso recebeu três métricas: "
           "Faithfulness, Factual Correctness em modo F1 e LLM Context Precision With Reference. O juiz foi "
           f"{status['modelo_configurado']}, com Ragas {status['versao_ragas']}, limite de {status['rpm_configurado']} RPM "
           "e temperatura omitida por incompatibilidade do modelo de raciocínio. A execução foi incremental e retomou "
           "os seis resultados piloto de CT20 e CT22, sem recalculá-los.")
    tab(doc, "Tabela 4 — Completude da avaliação Ragas",
        ["Casos", "Planejadas", "Válidas", "Falhas", "Ausentes", "Estado", "Retomada"], [[
            str(status["amostras_elegiveis"]), str(status["avaliacoes_planejadas"]), str(status["validas"]),
            str(status["falhas"]), str(status["ausentes"]), status["estado"], "Sim" if status["retomada"] else "Não",
        ]], "results/exec6/ragas_openai/status_avaliacao.json")
    rotulos = {
        "faithfulness": "Faithfulness",
        "factual_correctness": "Factual Correctness (F1)",
        "llm_context_precision_with_reference": "Context Precision",
    }
    linhas_metricas = []
    for metrica in ("faithfulness", "factual_correctness", "llm_context_precision_with_reference"):
        valores = por_metrica[metrica]
        linhas_metricas.append([
            rotulos[metrica], str(len(valores)), num(statistics.mean(valores)), num(statistics.median(valores)),
            num(min(valores)), num(max(valores)), str(sum(v == 1 for v in valores)), str(sum(v == 0 for v in valores)),
        ])
    tab(doc, "Tabela 5 — Estatísticas das métricas Ragas",
        ["Métrica", "n", "Média", "Mediana", "Mínimo", "Máximo", "Escore 1", "Escore 0"],
        linhas_metricas, "results/exec6/ragas_openai/metricas_ragas.csv")
    p(doc, "Faithfulness apresentou média muito alta (0,959): 13 dos 16 casos obtiveram 1,0; os menores valores "
           "foram CT20 (0,75) e CT07/CT13 (0,80). Context Precision também foi alta (0,927), com 13 casos em 1,0; "
           "CT04 e CT12 obtiveram 0,50, e CT22 obteve 0,833. Em contraste, Factual Correctness teve média 0,307 e "
           "mediana baixa, com sete escores 0. Isso sugere respostas apoiadas nos contextos, mas frequentemente "
           "incompletas ou com baixa correspondência bidirecional às referências.")

    doc.add_heading("3.1 Resultados por caso", 2)
    linhas_ragas = []
    for cid in sorted(ragas_caso):
        d = ragas_caso[cid]
        t = por_id.get(cid)
        linhas_ragas.append([
            cid,
            auditoria.ROTULO_CATEGORIA[t["categoria"]] if t else casos[cid].get("categoria", "—"),
            t["status"] if t else "—",
            num(d["faithfulness"]), num(d["factual_correctness"]),
            num(d["llm_context_precision_with_reference"]),
        ])
    tab(doc, "Tabela 6 — Cruzamento caso a caso",
        ["Caso", "Categoria", "Robot", "Faithfulness", "Factual F1", "Context Precision"],
        linhas_ragas, "output.xml e metricas_ragas.csv")

    doc.add_heading("4. Análise integrada dos oráculos", 1)
    lista(doc, [
        "O Robot aprovou 15 dos 16 casos avaliados pelo Ragas; CT09 foi o único reprovado nesse subconjunto.",
        "CT09 combinou Faithfulness=1,0 e Context Precision=1,0 com Factual Correctness=0,33. O padrão é compatível com resposta fundamentada, porém incompleta em relação à referência e ao termo obrigatório 30.",
        "Sete casos aprovados pelo Robot tiveram Factual Correctness=0 (CT01, CT04, CT05, CT08, CT12, CT13 e CT24). Isso evidencia que a presença de termos obrigatórios não garante cobertura das afirmações da referência.",
        "CT04 e CT12 tiveram Context Precision=0,50, indicando que parte dos três trechos recuperados estava mal posicionada ou era pouco útil para a resposta de referência, apesar da aprovação funcional.",
        "Os resultados não são contraditórios: Robot verifica regras discretas declaradas no golden dataset; Ragas decompõe afirmações e mede suporte, correspondência factual e qualidade relativa dos contextos.",
        "Não foi aplicado limiar de aprovação ao Ragas. Os escores são evidência quantitativa contínua, não substitutos automáticos do veredito funcional.",
    ])
    p(doc, "A principal conclusão técnica é que a camada de recuperação funciona bem na maioria dos casos elegíveis e "
           "o modelo tende a permanecer fiel ao material fornecido. Entretanto, a baixa Factual Correctness demonstra "
           "que fidelidade não equivale a completude ou coincidência com a resposta esperada. O sistema pode evitar "
           "alucinação e ainda omitir detalhes normativos importantes.")

    doc.add_heading("5. Comparação com a tentativa Ragas/Gemini", 1)
    p(doc, "A avaliação original em results/exec6/ragas, com juiz Gemini, produziu somente 3 valores válidos entre "
           "48 avaliações, com 44 falhas e 1 valor registrado como ausente. A causa dominante foi cota da API. Além "
           "disso, o valor ausente de Factual Correctness decorria da leitura da chave decorada "
           "factual_correctness(mode=f1), problema corrigido antes do lote OpenAI. Assim, os dados Gemini não sustentam "
           "comparação global entre juízes. Nos valores disponíveis, CT20 teve Faithfulness=0,75 e Context Precision=1,0, "
           "iguais aos valores preservados no piloto OpenAI; CT22 teve Faithfulness=1,0 em ambos.")

    doc.add_heading("6. Limitações", 1)
    lista(doc, [
        "O estudo usa um único documento, um único sistema RAG e 30 cenários; os resultados não generalizam para outros domínios.",
        "Somente 16 casos possuem referência e elegibilidade para as três métricas Ragas.",
        "O juiz LLM é não determinístico. CT20, por exemplo, produziu Factual Correctness 0,67 em uma execução isolada anterior e 0,50 no piloto consolidado; o relatório usa apenas o valor oficial consolidado.",
        "A temperatura foi omitida porque gpt-6.2-sol não aceita esse parâmetro no modo de raciocínio; o esforço de raciocínio não foi explicitamente fixado.",
        "As métricas Ragas dependem de decomposição e julgamento por outro LLM e não representam verdade absoluta.",
        "Factual Correctness baixo pode refletir omissão real, granularidade diferente das afirmações, redação da referência ou variação do juiz; casos críticos exigem inspeção humana.",
        "CT28 e CT30 não eram elegíveis para Ragas; por isso suas falhas conversacionais não receberam verificação semântica complementar.",
    ])

    doc.add_heading("7. Conclusões e recomendações", 1)
    p(doc, "A execução 6 apresenta bom desempenho funcional geral (90%), excelente resistência nas categorias de "
           "alucinação, robustez, segurança e desempenho, e fragilidade concentrada em continuidade conversacional. "
           "A avaliação semântica completa confirma forte fidelidade aos contextos e boa precisão da recuperação, mas "
           "revela lacuna importante de correção/completude factual. Portanto, a qualidade do sistema não deve ser "
           "resumida apenas pela taxa de aprovação Robot nem apenas pela média Ragas.")
    lista(doc, [
        "Revisar CT09, CT28 e CT30 com inspeção humana da resposta e dos trechos recuperados.",
        "Aprimorar recuperação e prompt para preservar números, exceções e relações normativas entre turnos.",
        "Revisar as referências dos sete casos com Factual Correctness=0 e verificar se a granularidade está compatível com a resposta esperada.",
        "Manter Robot e Ragas como camadas complementares e não converter escores Ragas em PASS/FAIL sem calibração humana.",
        "Em estudos futuros, executar ao menos três rodadas do juiz por caso e relatar média e dispersão.",
        "Fixar explicitamente modelo, versão do Ragas e esforço de raciocínio em novas campanhas experimentais.",
    ])

    doc.add_heading("Apêndice A — Resultado dos 30 casos Robot", 1)
    tab(doc, "Tabela 7 — Inventário completo dos cenários",
        ["Caso", "Categoria", "Status", "Objetivo/mensagem"], [[
            t["id"], auditoria.ROTULO_CATEGORIA[t["categoria"]], t["status"],
            t["mensagem"] or t["objetivo"],
        ] for t in testes], "results/exec6/output.xml")

    doc.add_heading("Apêndice B — Integridade das evidências", 1)
    tab(doc, "Tabela 8 — Hashes SHA-256",
        ["Arquivo", "SHA-256"], [[
            str(caminho.relative_to(RAIZ)).replace("\\", "/"), sha256(caminho)
        ] for caminho in (EXEC / "output.xml", EXEC / "respostas.jsonl", CSV_RAGAS, STATUS_RAGAS)],
        "cálculo local no momento da geração")

    doc.add_heading("Apêndice C — Configuração reproduzível", 1)
    p(doc, f"Branch de análise: refatoracaoRagas. Ragas: {status['versao_ragas']}. "
           f"Juiz: {status['modelo_configurado']}. RPM: {status['rpm_configurado']}. "
           f"Início registrado: {status['inicio_em']}. Término registrado: {status['concluido_em']}. "
           "Arquivo principal: results/exec6/ragas_openai/metricas_ragas.csv.")

    SAIDA.parent.mkdir(parents=True, exist_ok=True)
    doc.save(SAIDA)
    return SAIDA


if __name__ == "__main__":
    try:
        print(gerar())
    except Exception as erro:
        print(f"Erro: {erro}", file=sys.stderr)
        raise
