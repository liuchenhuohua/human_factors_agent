import json
from html import escape
from io import BytesIO

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.platypus import (
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from app.domain.analysis import AnalysisStatus
from app.domain.dataset import DatasetStatus
from app.domain.evidence import ReviewStatus
from app.domain.experiment import ExperimentStatus
from app.domain.preparation import PreparationStatus
from app.domain.project import ProjectStage
from app.domain.recommendation import RecommendationStatus
from app.domain.workspace import ProjectWorkspaceSnapshot


class DecisionPackageError(ValueError):
    pass


class DecisionPackageExporter:
    """Render one approved workspace snapshot into audit-ready formats."""

    version = "decision-package-v1"
    docx_content_type = (
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    )

    def build_docx(self, snapshot: ProjectWorkspaceSnapshot) -> bytes:
        self._require_exportable(snapshot)
        document = Document()
        self._configure_document(document)
        self._add_cover(document, snapshot)
        self._add_docx_sections(document, snapshot)
        stream = BytesIO()
        document.save(stream)
        return stream.getvalue()

    def build_pdf(self, snapshot: ProjectWorkspaceSnapshot) -> bytes:
        self._require_exportable(snapshot)
        pdfmetrics.registerFont(UnicodeCIDFont("STSong-Light"))
        stream = BytesIO()
        document = SimpleDocTemplate(
            stream,
            pagesize=letter,
            rightMargin=0.65 * inch,
            leftMargin=0.65 * inch,
            topMargin=0.65 * inch,
            bottomMargin=0.65 * inch,
            title="人因工程研究决策报告",
            author="人因工程个人助手",
        )
        styles = self._pdf_styles()
        story = self._build_pdf_story(snapshot, styles)
        document.build(story, onFirstPage=self._pdf_footer, onLaterPages=self._pdf_footer)
        return stream.getvalue()

    def build_json(self, snapshot: ProjectWorkspaceSnapshot) -> bytes:
        self._require_exportable(snapshot)
        payload = {
            "export_version": self.version,
            "workspace": snapshot.model_dump(mode="json"),
        }
        return json.dumps(
            payload,
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ).encode("utf-8")

    @staticmethod
    def _require_exportable(snapshot: ProjectWorkspaceSnapshot) -> None:
        if (
            snapshot.project.stage is not ProjectStage.PROBLEM_FRAME_APPROVED
            or snapshot.project.problem_frame is None
        ):
            raise DecisionPackageError("Approved problem frame is required for export")
        evidence = snapshot.evidence
        if (
            evidence is None
            or evidence.stale
            or evidence.synthesis is None
            or evidence.synthesis.status is not ReviewStatus.APPROVED
        ):
            raise DecisionPackageError("Approved evidence synthesis is required for export")
        experiment = snapshot.experiment_plan
        if experiment is None or experiment.status is not ExperimentStatus.APPROVED:
            raise DecisionPackageError("Approved experiment plan is required for export")
        preparation = snapshot.preparation
        if (
            preparation is None
            or preparation.power_analysis is None
            or preparation.power_analysis.status is not PreparationStatus.APPROVED
            or preparation.data_contract is None
            or preparation.data_contract.status is not PreparationStatus.APPROVED
        ):
            raise DecisionPackageError(
                "Approved power analysis and data contract are required for export"
            )
        report = snapshot.recommendation_report
        if report is None or report.status is not RecommendationStatus.APPROVED:
            raise DecisionPackageError(
                "Approve the current human-factors recommendation report before export"
            )
        analysis = snapshot.analysis
        if (
            analysis is None
            or analysis.plan is None
            or analysis.plan.status is not AnalysisStatus.APPROVED
            or analysis.result is None
            or analysis.result.status is not AnalysisStatus.APPROVED
        ):
            raise DecisionPackageError("Approved analysis result is required for export")
        datasets = snapshot.datasets
        if (
            datasets is None
            or datasets.active_dataset_id is None
            or not any(
                item.id == datasets.active_dataset_id
                and item.status is DatasetStatus.ANALYSIS_READY
                for item in datasets.datasets
            )
        ):
            raise DecisionPackageError("Analysis-ready dataset is required for export")

    @staticmethod
    def _configure_document(document: Document) -> None:
        section = document.sections[0]
        section.page_width = Inches(8.5)
        section.page_height = Inches(11)
        section.top_margin = Inches(0.72)
        section.bottom_margin = Inches(0.72)
        section.left_margin = Inches(0.75)
        section.right_margin = Inches(0.75)
        section.start_type = WD_SECTION.NEW_PAGE
        styles = document.styles
        for name, size, bold in [
            ("Normal", 10.5, False),
            ("Title", 24, True),
            ("Subtitle", 12, False),
            ("Heading 1", 16, True),
            ("Heading 2", 12.5, True),
        ]:
            style = styles[name]
            style.font.name = "Microsoft YaHei"
            style.font.size = Pt(size)
            style.font.bold = bold
            style.font.color.rgb = RGBColor(0, 0, 0)
            style._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
        styles["Normal"].paragraph_format.space_after = Pt(6)
        styles["Normal"].paragraph_format.line_spacing = 1.15
        styles["Heading 1"].paragraph_format.space_before = Pt(16)
        styles["Heading 1"].paragraph_format.space_after = Pt(8)
        styles["Heading 2"].paragraph_format.space_before = Pt(10)
        styles["Heading 2"].paragraph_format.space_after = Pt(5)
        title_properties = styles["Title"]._element.get_or_add_pPr()
        title_border = title_properties.find(qn("w:pBdr"))
        if title_border is not None:
            title_properties.remove(title_border)

    def _add_cover(self, document: Document, snapshot: ProjectWorkspaceSnapshot) -> None:
        title = document.add_paragraph(style="Title")
        title.alignment = WD_ALIGN_PARAGRAPH.CENTER
        title.add_run("人因工程研究决策报告")
        subtitle = document.add_paragraph(style="Subtitle")
        subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
        subtitle.add_run(snapshot.project.intake.name)
        document.add_paragraph("")
        self._docx_key_value_table(
            document,
            [
                ("项目编号", str(snapshot.project.id)),
                ("目标人群", snapshot.project.intake.population),
                ("工作情境", snapshot.project.intake.context),
                ("导出版本", self.version),
                ("导出时间", snapshot.retrieved_at.isoformat()),
            ],
        )
        report = snapshot.recommendation_report
        document.add_heading("决策摘要", level=1)
        document.add_paragraph(report.executive_summary)
        document.add_paragraph(
            "本报告中的统计依据来自已批准的分析结果。建议仍需结合现场安全、资源、"
            "法规和组织责任进行实施决策。"
        )
        document.add_page_break()

    def _add_docx_sections(
        self,
        document: Document,
        snapshot: ProjectWorkspaceSnapshot,
    ) -> None:
        project = snapshot.project
        document.add_heading("研究问题", level=1)
        document.add_paragraph(project.intake.pain_point)
        if project.problem_frame is not None:
            document.add_heading("批准的研究问题", level=2)
            document.add_paragraph(project.problem_frame.research_question)
            self._docx_bullets(document, project.problem_frame.human_factors_constructs)

        evidence = snapshot.evidence
        if evidence is not None and evidence.synthesis is not None:
            synthesis = evidence.synthesis
            document.add_heading("证据综合", level=1)
            document.add_paragraph(
                f"证据矩阵包含 {len(synthesis.matrix)} 条已批准证据。"
            )
            rows = [
                [
                    item.citation,
                    item.design_and_sample,
                    "；".join(item.findings_and_effects) or "未报告",
                    self._label(item.appraisal_confidence.value),
                ]
                for item in synthesis.matrix
            ]
            self._docx_table(
                document,
                ["来源", "设计与样本", "发现与效应", "置信度"],
                rows,
                [1.45, 1.6, 2.55, 0.8],
            )
            document.add_heading("证据缺口与警示", level=2)
            self._docx_bullets(
                document,
                [*synthesis.evidence_gaps, *synthesis.cautions],
            )

        experiment = snapshot.experiment_plan
        if experiment is not None:
            document.add_page_break()
            document.add_heading("实验方案", level=1)
            document.add_paragraph(experiment.objective)
            self._docx_key_value_table(
                document,
                [
                    ("设计类型", self._label(experiment.design_type.value)),
                    ("实验条件", "；".join(item.name for item in experiment.conditions)),
                    ("目标人群", experiment.participant_plan.target_population),
                    ("随机化", experiment.randomization_plan),
                    ("顺序平衡", experiment.counterbalancing_plan),
                ],
            )

        preparation = snapshot.preparation
        if preparation is not None and preparation.power_analysis is not None:
            power = preparation.power_analysis
            document.add_heading("样本量与数据契约", level=1)
            self._docx_key_value_table(
                document,
                [
                    ("功效分析方法", power.method),
                    ("效应量", f"{power.request.effect_size:g}"),
                    ("显著性水平", f"{power.request.alpha:g}"),
                    ("目标检验效能", f"{power.request.target_power:g}"),
                    ("原始总样本量", str(power.primary_result.nominal_total_n)),
                    ("脱落调整后", str(power.primary_result.adjusted_total_n)),
                ],
            )
            if preparation.data_contract is not None:
                contract = preparation.data_contract
                document.add_paragraph(f"数据行含义：{contract.row_grain}")
                self._docx_table(
                    document,
                    ["字段", "标签", "类型", "角色", "必填"],
                    [
                        [
                            field.key,
                            field.label,
                            self._label(field.data_type.value),
                            self._label(field.role.value),
                            "是" if field.required else "否",
                        ]
                        for field in contract.fields
                    ],
                    [1.3, 1.6, 1.0, 1.45, 0.65],
                )

        dataset = self._active_dataset(snapshot)
        document.add_heading("数据质量", level=1)
        report = dataset.quality_report
        self._docx_key_value_table(
            document,
            [
                ("数据版本", str(dataset.version)),
                ("文件", dataset.filename),
                ("SHA 256", dataset.sha256),
                ("数据行", str(report.row_count)),
                ("错误", str(report.error_count)),
                ("警告", str(report.warning_count)),
                ("校验器", report.validator_version),
            ],
        )

        analysis = snapshot.analysis
        result = analysis.result
        test = result.test_result
        document.add_heading("统计结果", level=1)
        self._docx_key_value_table(
            document,
            [
                ("检验", test.test_name),
                (test.statistic_name, f"{test.statistic:.4g}"),
                ("p 值", f"{test.p_value:.4g}"),
                (test.effect_size_name, f"{test.effect_size:.4g}"),
                ("分析观测数", str(result.observations_analyzed)),
                ("分析代码", result.analysis_code_version),
            ],
        )
        document.add_paragraph(test.conclusion)
        self._docx_table(
            document,
            ["组别或变量", "N", "均值", "标准差", "中位数", "范围"],
            [
                [
                    item.group,
                    str(item.n),
                    f"{item.mean:.4g}",
                    "—" if item.standard_deviation is None else f"{item.standard_deviation:.4g}",
                    f"{item.median:.4g}",
                    f"{item.minimum:.4g} 至 {item.maximum:.4g}",
                ]
                for item in result.descriptives
            ],
            [1.5, 0.5, 0.85, 0.9, 0.85, 1.4],
        )
        document.add_heading("统计诊断", level=2)
        self._docx_bullets(
            document,
            [f"{item.name}：{item.interpretation}" for item in result.diagnostics],
        )

        recommendations = snapshot.recommendation_report
        document.add_heading("人因结论", level=1)
        for item in recommendations.conclusions:
            document.add_heading(item.statement, level=2)
            document.add_paragraph(item.statistical_basis)
            document.add_paragraph(item.practical_significance)
            document.add_paragraph(f"适用范围：{item.applicability}")
            self._docx_bullets(document, item.limitations)

        document.add_heading("行动建议", level=1)
        by_id = {item.id: item for item in recommendations.recommendations}
        for order, recommendation_id in enumerate(
            recommendations.implementation_sequence,
            start=1,
        ):
            item = by_id[recommendation_id]
            document.add_heading(f"{order} {item.title}", level=2)
            document.add_paragraph(item.action)
            self._docx_key_value_table(
                document,
                [
                    ("优先级", self._label(item.priority.value)),
                    ("类型", self._label(item.category.value)),
                    ("所应对风险", item.risk_addressed),
                    ("预期收益", item.expected_benefit),
                ],
            )
            document.add_paragraph("实施步骤")
            self._docx_numbered(document, item.implementation_steps)
            document.add_paragraph("验证指标")
            self._docx_bullets(document, item.verification_metrics)

        document.add_heading("持续监测与报告限制", level=1)
        self._docx_bullets(document, recommendations.monitoring_plan)
        self._docx_bullets(document, recommendations.report_limitations)
        document.add_page_break()
        document.add_heading("版本与审计清单", level=1)
        self._docx_table(
            document,
            ["产物", "标识或版本", "状态"],
            self._manifest_rows(snapshot),
            [1.55, 3.9, 0.95],
        )

    @staticmethod
    def _docx_bullets(document: Document, items: list[str]) -> None:
        for item in items:
            document.add_paragraph(item, style="List Bullet")

    @staticmethod
    def _docx_numbered(document: Document, items: list[str]) -> None:
        for index, item in enumerate(items, start=1):
            document.add_paragraph(f"{index}. {item}")

    def _docx_key_value_table(
        self,
        document: Document,
        items: list[tuple[str, str]],
    ) -> None:
        self._docx_table(document, ["项目", "内容"], [list(item) for item in items], [1.35, 5.05])

    @staticmethod
    def _docx_table(
        document: Document,
        headers: list[str],
        rows: list[list[str]],
        widths: list[float],
    ) -> None:
        table = document.add_table(rows=1, cols=len(headers))
        table.autofit = False
        table.style = "Table Grid"
        for index, header in enumerate(headers):
            cell = table.rows[0].cells[index]
            cell.width = Inches(widths[index])
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            shading = OxmlElement("w:shd")
            shading.set(qn("w:fill"), "24496B")
            cell._tc.get_or_add_tcPr().append(shading)
            run = cell.paragraphs[0].add_run(header)
            run.bold = True
            run.font.color.rgb = RGBColor(255, 255, 255)
        header_properties = table.rows[0]._tr.get_or_add_trPr()
        repeat = OxmlElement("w:tblHeader")
        repeat.set(qn("w:val"), "true")
        header_properties.append(repeat)
        for row_index, values in enumerate(rows):
            cells = table.add_row().cells
            for index, value in enumerate(values):
                cells[index].width = Inches(widths[index])
                cells[index].vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
                cells[index].text = str(value)
                if row_index % 2:
                    shading = OxmlElement("w:shd")
                    shading.set(qn("w:fill"), "F2F6FA")
                    cells[index]._tc.get_or_add_tcPr().append(shading)
        document.add_paragraph("")

    def _build_pdf_story(self, snapshot: ProjectWorkspaceSnapshot, styles: dict):
        story = [
            Paragraph("人因工程研究决策报告", styles["title"]),
            Paragraph(escape(snapshot.project.intake.name), styles["subtitle"]),
            Spacer(1, 18),
            self._pdf_key_value_table(
                [
                    ("项目编号", str(snapshot.project.id)),
                    ("目标人群", snapshot.project.intake.population),
                    ("工作情境", snapshot.project.intake.context),
                    ("导出版本", self.version),
                    ("导出时间", snapshot.retrieved_at.isoformat()),
                ],
                styles,
            ),
            Spacer(1, 14),
            Paragraph("决策摘要", styles["h1"]),
            Paragraph(escape(snapshot.recommendation_report.executive_summary), styles["body"]),
            PageBreak(),
            Paragraph("研究问题", styles["h1"]),
            Paragraph(escape(snapshot.project.intake.pain_point), styles["body"]),
        ]
        if snapshot.project.problem_frame is not None:
            story.extend(
                [
                    Paragraph("批准的研究问题", styles["h2"]),
                    Paragraph(
                        escape(snapshot.project.problem_frame.research_question),
                        styles["body"],
                    ),
                ]
            )
        evidence = snapshot.evidence
        if evidence is not None and evidence.synthesis is not None:
            story.extend(
                [
                    Paragraph("证据综合", styles["h1"]),
                    Paragraph(
                        f"证据矩阵包含 {len(evidence.synthesis.matrix)} 条已批准证据。",
                        styles["body"],
                    ),
                    self._pdf_table(
                        ["来源", "设计与样本", "发现与效应", "置信度"],
                        [
                            [
                                item.citation,
                                item.design_and_sample,
                                "；".join(item.findings_and_effects) or "未报告",
                                self._label(item.appraisal_confidence.value),
                            ]
                            for item in evidence.synthesis.matrix
                        ],
                        [1.3, 1.45, 2.75, 0.75],
                        styles,
                    ),
                ]
            )
        experiment = snapshot.experiment_plan
        if experiment is not None:
            story.extend(
                [
                    Paragraph("实验方案", styles["h1"]),
                    Paragraph(escape(experiment.objective), styles["body"]),
                    self._pdf_key_value_table(
                        [
                            ("设计类型", self._label(experiment.design_type.value)),
                            ("实验条件", "；".join(item.name for item in experiment.conditions)),
                            ("目标人群", experiment.participant_plan.target_population),
                        ],
                        styles,
                    ),
                ]
            )
        preparation = snapshot.preparation
        if preparation is not None and preparation.power_analysis is not None:
            power = preparation.power_analysis
            story.extend(
                [
                    Paragraph("样本量与数据契约", styles["h1"]),
                    self._pdf_key_value_table(
                        [
                            ("功效分析方法", power.method),
                            ("原始总样本量", str(power.primary_result.nominal_total_n)),
                            ("脱落调整后", str(power.primary_result.adjusted_total_n)),
                        ],
                        styles,
                    ),
                ]
            )
        dataset = self._active_dataset(snapshot)
        story.extend(
            [
                Paragraph("数据质量", styles["h1"]),
                self._pdf_key_value_table(
                    [
                        ("数据版本", str(dataset.version)),
                        ("文件", dataset.filename),
                        ("SHA 256", dataset.sha256),
                        ("数据行", str(dataset.quality_report.row_count)),
                        ("错误", str(dataset.quality_report.error_count)),
                        ("警告", str(dataset.quality_report.warning_count)),
                    ],
                    styles,
                ),
            ]
        )
        result = snapshot.analysis.result
        test = result.test_result
        story.extend(
            [
                Paragraph("统计结果", styles["h1"]),
                self._pdf_key_value_table(
                    [
                        ("检验", test.test_name),
                        (test.statistic_name, f"{test.statistic:.4g}"),
                        ("p 值", f"{test.p_value:.4g}"),
                        (test.effect_size_name, f"{test.effect_size:.4g}"),
                        ("分析观测数", str(result.observations_analyzed)),
                    ],
                    styles,
                ),
                Paragraph(escape(test.conclusion), styles["body"]),
                Paragraph("统计诊断", styles["h2"]),
                *[
                    Paragraph(
                        f"• {escape(item.name)}：{escape(item.interpretation)}",
                        styles["body"],
                    )
                    for item in result.diagnostics
                ],
            ]
        )
        recommendations = snapshot.recommendation_report
        story.append(Paragraph("人因结论", styles["h1"]))
        for item in recommendations.conclusions:
            story.extend(
                [
                    Paragraph(escape(item.statement), styles["h2"]),
                    Paragraph(escape(item.statistical_basis), styles["body"]),
                    Paragraph(escape(item.practical_significance), styles["body"]),
                    Paragraph(f"适用范围：{escape(item.applicability)}", styles["body"]),
                ]
            )
        story.append(Paragraph("行动建议", styles["h1"]))
        by_id = {item.id: item for item in recommendations.recommendations}
        for order, item_id in enumerate(recommendations.implementation_sequence, start=1):
            item = by_id[item_id]
            story.extend(
                [
                    Paragraph(f"{order} {escape(item.title)}", styles["h2"]),
                    Paragraph(escape(item.action), styles["body"]),
                    self._pdf_key_value_table(
                        [
                            ("优先级", self._label(item.priority.value)),
                            ("类型", self._label(item.category.value)),
                            ("所应对风险", item.risk_addressed),
                            ("预期收益", item.expected_benefit),
                        ],
                        styles,
                    ),
                    Paragraph("实施步骤", styles["h3"]),
                    *[
                        Paragraph(f"{index}. {escape(step)}", styles["body"])
                        for index, step in enumerate(item.implementation_steps, start=1)
                    ],
                    Paragraph("验证指标", styles["h3"]),
                    *[
                        Paragraph(f"• {escape(metric)}", styles["body"])
                        for metric in item.verification_metrics
                    ],
                ]
            )
        story.extend(
            [
                Paragraph("版本与审计清单", styles["h1"]),
                self._pdf_table(
                    ["产物", "标识或版本", "状态"],
                    self._manifest_rows(snapshot),
                    [1.45, 4.1, 0.95],
                    styles,
                ),
            ]
        )
        return story

    @staticmethod
    def _pdf_styles() -> dict:
        base = getSampleStyleSheet()
        return {
            "title": ParagraphStyle(
                "ChineseTitle",
                parent=base["Title"],
                fontName="STSong-Light",
                fontSize=22,
                leading=30,
                textColor=colors.black,
                alignment=TA_CENTER,
                spaceAfter=12,
            ),
            "subtitle": ParagraphStyle(
                "ChineseSubtitle",
                parent=base["Normal"],
                fontName="STSong-Light",
                fontSize=12,
                leading=18,
                alignment=TA_CENTER,
                textColor=colors.black,
            ),
            "h1": ParagraphStyle(
                "ChineseH1",
                parent=base["Heading1"],
                fontName="STSong-Light",
                fontSize=15,
                leading=21,
                textColor=colors.black,
                spaceBefore=14,
                spaceAfter=7,
            ),
            "h2": ParagraphStyle(
                "ChineseH2",
                parent=base["Heading2"],
                fontName="STSong-Light",
                fontSize=12,
                leading=18,
                textColor=colors.black,
                spaceBefore=9,
                spaceAfter=5,
            ),
            "h3": ParagraphStyle(
                "ChineseH3",
                parent=base["Heading3"],
                fontName="STSong-Light",
                fontSize=10.5,
                leading=15,
                textColor=colors.black,
                spaceBefore=7,
                spaceAfter=4,
            ),
            "body": ParagraphStyle(
                "ChineseBody",
                parent=base["BodyText"],
                fontName="STSong-Light",
                fontSize=9.5,
                leading=15,
                textColor=colors.black,
                spaceAfter=5,
            ),
            "table": ParagraphStyle(
                "ChineseTable",
                parent=base["BodyText"],
                fontName="STSong-Light",
                fontSize=8.5,
                leading=12,
                textColor=colors.black,
            ),
            "table_header": ParagraphStyle(
                "ChineseTableHeader",
                parent=base["BodyText"],
                fontName="STSong-Light",
                fontSize=8.5,
                leading=12,
                textColor=colors.white,
            ),
        }

    @staticmethod
    def _pdf_key_value_table(items: list[tuple[str, str]], styles: dict) -> Table:
        return DecisionPackageExporter._pdf_table(
            ["项目", "内容"],
            [list(item) for item in items],
            [1.3, 5.2],
            styles,
        )

    @staticmethod
    def _pdf_table(
        headers: list[str],
        rows: list[list[str]],
        widths: list[float],
        styles: dict,
    ) -> Table:
        data = [
            [Paragraph(escape(str(item)), styles["table_header"]) for item in headers]
        ]
        data.extend(
            [Paragraph(escape(str(item)), styles["table"]) for item in row]
            for row in rows
        )
        table = Table(
            data,
            colWidths=[width * inch for width in widths],
            repeatRows=1,
            hAlign="LEFT",
        )
        style_commands = [
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#24496B")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#D9D9D9")),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("LEFTPADDING", (0, 0), (-1, -1), 6),
            ("RIGHTPADDING", (0, 0), (-1, -1), 6),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ]
        for index in range(2, len(data), 2):
            style_commands.append(
                ("BACKGROUND", (0, index), (-1, index), colors.HexColor("#F2F6FA"))
            )
        table.setStyle(TableStyle(style_commands))
        return table

    @staticmethod
    def _pdf_footer(canvas, document) -> None:
        canvas.saveState()
        canvas.setFont("STSong-Light", 8)
        canvas.setFillColor(colors.HexColor("#666666"))
        canvas.drawCentredString(letter[0] / 2, 0.35 * inch, f"第 {document.page} 页")
        canvas.restoreState()

    @staticmethod
    def _active_dataset(snapshot: ProjectWorkspaceSnapshot):
        return next(
            item
            for item in snapshot.datasets.datasets
            if item.id == snapshot.datasets.active_dataset_id
        )

    @staticmethod
    def _label(value: str) -> str:
        labels = {
            "approved": "已批准",
            "analysis_ready": "可用于分析",
            "problem_frame_approved": "问题界定已批准",
            "high": "高",
            "moderate": "中等",
            "medium": "中",
            "low": "低",
            "unclear": "不明确",
            "within_subjects": "被试内设计",
            "between_subjects": "被试间设计",
            "mixed": "混合设计",
            "quasi_experimental": "准实验设计",
            "work_system_design": "工作系统设计",
            "interface_design": "界面设计",
            "procedure": "程序与流程",
            "training": "培训",
            "environment": "环境",
            "monitoring": "持续监测",
            "further_research": "进一步研究",
            "string": "文本",
            "integer": "整数",
            "float": "数值",
            "category": "类别",
            "boolean": "布尔值",
            "datetime": "日期时间",
            "identifier": "标识符",
            "condition": "实验条件",
            "trial": "试次",
            "timestamp": "时间戳",
            "independent": "自变量",
            "dependent": "因变量",
            "control": "控制变量",
            "covariate": "协变量",
            "manipulation_check": "操纵检查",
        }
        return labels.get(value, value.replace("_", " "))

    @staticmethod
    def _manifest_rows(snapshot: ProjectWorkspaceSnapshot) -> list[list[str]]:
        evidence = snapshot.evidence.synthesis
        experiment = snapshot.experiment_plan
        power = snapshot.preparation.power_analysis
        contract = snapshot.preparation.data_contract
        dataset = DecisionPackageExporter._active_dataset(snapshot)
        analysis = snapshot.analysis.result
        recommendation = snapshot.recommendation_report
        return [
            [
                "问题界定",
                f"版本 {snapshot.project.problem_frame_version}",
                DecisionPackageExporter._label(snapshot.project.stage.value),
            ],
            ["证据综合", str(evidence.id), DecisionPackageExporter._label(evidence.status.value)],
            ["实验方案", str(experiment.id), DecisionPackageExporter._label(experiment.status.value)],
            ["功效分析", str(power.id), DecisionPackageExporter._label(power.status.value)],
            ["数据契约", str(contract.id), DecisionPackageExporter._label(contract.status.value)],
            [
                "活动数据集",
                f"v{dataset.version} {dataset.sha256}",
                DecisionPackageExporter._label(dataset.status.value),
            ],
            ["统计结果", str(analysis.id), DecisionPackageExporter._label(analysis.status.value)],
            ["人因建议", str(recommendation.id), DecisionPackageExporter._label(recommendation.status.value)],
        ]
