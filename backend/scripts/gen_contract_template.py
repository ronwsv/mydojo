"""
Gera o PDF do contrato-base de prestação de serviços educacionais.

Saída: /tmp/contrato_base.pdf  - modelo para subir como template no DocuSeal.
Conteúdo extraído de contrato_modelo.md.

Uso: docker exec bizcore_backend python scripts/gen_contract_template.py
"""

from fpdf import FPDF
from fpdf.enums import XPos, YPos

AZUL = (30, 58, 95)
LARANJA = (240, 123, 48)
CINZA = (60, 60, 60)

# (tipo, texto) - tipos: h1, parte, sub, clausula, item, assinatura
CONTEUDO = [
    ("h1", "Contrato de Prestação de Serviços Educacionais"),
    ("sub", "Aulas regulares de idiomas"),

    ("parte", "CONTRATANTE (Pessoa Física)"),
    ("campo", "Nome completo: _______________________________________________"),
    ("campo", "CPF: ______________________   Telefone/WhatsApp: ________________"),
    ("campo", "E-mail: _______________________________________________________"),

    ("parte", "CONTRATADA"),
    ("campo", "Razão social: __________________________________________________"),
    ("campo", "CNPJ/MEI: ______________________   Responsável: ________________"),

    ("texto", "As partes acima identificadas têm entre si, justo e contratado, o seguinte:"),

    ("clausula", "CLÁUSULA 1 - DO OBJETO"),
    ("item", "1.1. O presente contrato tem por objeto a prestação de serviços educacionais de idiomas, com foco no desenvolvimento da comunicação."),
    ("item", "1.2. O serviço possui natureza educacional continuada, não havendo garantia de resultados específicos, os quais dependem do empenho, disciplina, assiduidade e participação ativa do CONTRATANTE."),

    ("clausula", "CLÁUSULA 2 - DA MODALIDADE, CARGA HORÁRIA E FORMATO"),
    ("item", "2.1. Modalidade contratada: ______________________________________"),
    ("item", "2.2. As aulas ocorrerão de forma online e ao vivo, salvo acordo diverso."),
    ("item", "2.3. A modalidade, frequência e carga horária constituem condição essencial deste contrato."),
    ("item", "2-A.1. Os dias e horários serão definidos de comum acordo no início da vigência. Alterações poderão ocorrer mediante disponibilidade da agenda e concordância entre as partes."),

    ("clausula", "CLÁUSULA 3 - DA VIGÊNCIA"),
    ("item", "3.1. O contrato terá duração de ______ ( ) meses, com início na data da primeira aula."),
    ("item", "3.2. Durante a vigência, não será permitida a redução de plano, carga horária ou frequência contratada."),
    ("item", "3.3. A renovação dependerá de novo acordo formal entre as partes."),

    ("clausula", "CLÁUSULA 4 - DO VALOR E PAGAMENTO"),
    ("item", "4.1. Valor mensal: R$ ______________  com vencimento no dia ______ de cada mês."),
    ("item", "4.2. O valor contratado considera desconto por fidelidade, condicionado à pontualidade nos pagamentos."),
    ("item", "4.3. A inadimplência superior a 5 (cinco) dias implicará na suspensão automática das aulas até a regularização do débito."),
    ("item", "4.4. Em caso de atraso, incidirá multa de 2% (dois por cento) sobre o valor devido, além de juros de 1% (um por cento) ao mês, calculados pro rata die."),
    ("item", "4.5. Permanecendo o débito em aberto após o prazo concedido, a CONTRATADA poderá proceder com a inscrição do nome do CONTRATANTE nos órgãos de proteção ao crédito, nos termos da legislação vigente."),
    ("item", "4-A. Durante a vigência será permitida exclusivamente a migração para planos superiores (upgrade). A redução de plano somente será possível na renovação."),
    ("item", "4-B. O CONTRATANTE poderá solicitar a suspensão temporária do contrato por até 30 (trinta) dias corridos, uma única vez, mediante aviso formal com antecedência mínima de 7 (sete) dias. A suspensão não isenta o pagamento da mensalidade vigente, destinando-se à manutenção da vaga e do horário."),
    ("item", "4-C. O valor mensal pago refere-se à reserva de horário fixo na agenda da CONTRATADA, exclusivo e indisponível para outros alunos durante toda a vigência."),

    ("clausula", "CLÁUSULA 5 - DO CANCELAMENTO E REPOSIÇÃO"),
    ("item", "5.1. Cancelamentos deverão ser comunicados com antecedência mínima de 12 (doze) horas. Fora do prazo, serão considerados como aula ministrada."),
    ("item", "5.2. Reposições, quando autorizadas, não são acumulativas nem transferíveis para meses subsequentes."),
    ("item", "5.3. O não comparecimento sem aviso prévio (no-show) será considerado como aula ministrada, sem direito à reposição."),

    ("clausula", "CLÁUSULA 6 - DO RECESSO, FERIADOS E CALENDÁRIO"),
    ("item", "6.1. Poderá haver recesso de até 15 (quinze) dias corridos por semestre, sem aulas, reposição ou desconto."),
    ("item", "6.2. Aulas que coincidirem com feriados não serão realizadas, não havendo reposição ou desconto. A mensalidade permanece fixa independentemente de variações no calendário."),

    ("clausula", "CLÁUSULA 7 - DA RESCISÃO CONTRATUAL"),
    ("item", "7.1. A rescisão deverá ser solicitada por escrito com antecedência mínima de 30 (trinta) dias."),
    ("item", "7.2. Em caso de rescisão antecipada, será aplicada multa equivalente a 30% (trinta por cento) sobre os valores vincendos até o término do contrato."),

    ("clausula", "CLÁUSULA 8 - DA CONFIDENCIALIDADE"),
    ("item", "8.1. Todas as informações compartilhadas entre as partes são confidenciais. É vedado o compartilhamento, reprodução ou uso indevido de qualquer conteúdo, material ou informação, por qualquer meio."),
    ("item", "8.2. Esta obrigação permanece válida por prazo indeterminado, mesmo após o término do contrato."),

    ("clausula", "CLÁUSULA 9 - DAS OBRIGAÇÕES DAS PARTES"),
    ("item", "9.1. A CONTRATADA compromete-se a prestar os serviços com qualidade, ética, profissionalismo e pontualidade."),
    ("item", "9.2. O CONTRATANTE compromete-se a cumprir os pagamentos e respeitar os horários estabelecidos."),
    ("item", "9-A. A CONTRATADA poderá rescindir o contrato imediatamente em caso de comportamento inadequado, desrespeito ou conduta incompatível com a relação profissional, sem prejuízo das obrigações financeiras vigentes."),

    ("clausula", "CLÁUSULA 10 - DAS DISPOSIÇÕES GERAIS"),
    ("item", "10.1. Este contrato não estabelece qualquer vínculo empregatício ou societário entre as partes."),
    ("item", "10.2. Os materiais disponibilizados são de uso exclusivo do CONTRATANTE, sendo proibida sua reprodução ou distribuição."),

    ("clausula", "CLÁUSULA 11 - DO FORO"),
    ("item", "11.1. Fica eleito o foro da Comarca de ____________________ para dirimir quaisquer controvérsias oriundas deste contrato."),

    ("clausula", "ASSINATURA ELETRÔNICA"),
    ("item", "Nos termos da Medida Provisória nº 2.200-2/2001, as partes reconhecem como válida a assinatura eletrônica do presente contrato, realizada por meio de plataforma digital, dispensando-se a assinatura física."),

    ("assinatura", "Assinatura do aluno"),
]


class ContractPDF(FPDF):
    def header(self):
        if self.page_no() == 1:
            return
        self.set_font("Helvetica", "I", 8)
        self.set_text_color(150, 150, 150)
        self.cell(0, 8, "Contrato de Prestação de Serviços Educacionais", align="L")
        self.ln(10)

    def footer(self):
        self.set_y(-15)
        self.set_font("Helvetica", "I", 8)
        self.set_text_color(150, 150, 150)
        self.cell(0, 10, f"Página {self.page_no()}", align="C")


def main():
    pdf = ContractPDF(format="A4")
    pdf.set_auto_page_break(auto=True, margin=20)
    pdf.set_margins(20, 20, 20)
    pdf.add_page()

    for tipo, texto in CONTEUDO:
        if tipo == "h1":
            pdf.set_font("Helvetica", "B", 18)
            pdf.set_text_color(*AZUL)
            pdf.multi_cell(0, 9, texto, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
            pdf.set_draw_color(*LARANJA)
            pdf.set_line_width(1)
            y = pdf.get_y() + 1
            pdf.line(20, y, 75, y)
            pdf.ln(6)
        elif tipo == "sub":
            pdf.set_font("Helvetica", "", 11)
            pdf.set_text_color(*CINZA)
            pdf.multi_cell(0, 6, texto, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
            pdf.ln(4)
        elif tipo == "parte":
            pdf.ln(2)
            pdf.set_font("Helvetica", "B", 10)
            pdf.set_text_color(*AZUL)
            pdf.multi_cell(0, 6, texto, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
            pdf.ln(1)
        elif tipo == "campo":
            pdf.set_font("Helvetica", "", 9.5)
            pdf.set_text_color(*CINZA)
            pdf.multi_cell(0, 6, texto, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        elif tipo == "texto":
            pdf.ln(3)
            pdf.set_font("Helvetica", "I", 9.5)
            pdf.set_text_color(*CINZA)
            pdf.multi_cell(0, 5.5, texto, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
            pdf.ln(2)
        elif tipo == "clausula":
            pdf.ln(3)
            pdf.set_font("Helvetica", "B", 10.5)
            pdf.set_text_color(*AZUL)
            pdf.multi_cell(0, 6, texto, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
            pdf.ln(1)
        elif tipo == "item":
            pdf.set_font("Helvetica", "", 9.5)
            pdf.set_text_color(*CINZA)
            pdf.multi_cell(0, 5.2, texto, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
            pdf.ln(0.8)
        elif tipo == "assinatura":
            pdf.ln(22)
            pdf.set_draw_color(120, 120, 120)
            pdf.set_line_width(0.3)
            cx = pdf.get_x()
            pdf.line(cx, pdf.get_y(), cx + 85, pdf.get_y())
            pdf.ln(2)
            pdf.set_font("Helvetica", "", 9)
            pdf.set_text_color(*CINZA)
            pdf.cell(0, 5, texto, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
            pdf.ln(2)
            pdf.set_font("Helvetica", "I", 8)
            pdf.set_text_color(150, 150, 150)
            pdf.cell(0, 5, "Local e data: _______________________, ____ / ____ / ______")

    pdf.output("/tmp/contrato_base.pdf")
    print("PDF gerado em /tmp/contrato_base.pdf")


if __name__ == "__main__":
    main()
