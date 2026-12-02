"""Generador y validador de exámenes para Moodle (formatos Moodle XML y GIFT).

Convierte definiciones en YAML o JSON a archivos listos para importar en el
Banco de Preguntas de Moodle (Moodle), preservando fórmulas LaTeX/MathJax
y ecuaciones químicas con ``\\ce{...}``.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml
from lxml import etree

SUPPORTED_TYPES = {
    "multichoice",
    "truefalse",
    "shortanswer",
    "numerical",
    "matching",
    "essay",
}

_GIFT_ESCAPE_RE = re.compile(r"([~=#{}:\n])")


@dataclass
class ExamSummary:
    """Resumen del examen generado."""

    titulo: str
    categoria: str
    total_preguntas: int
    puntuacion_total: float
    xml_path: Path | None = None
    gift_path: Path | None = None


def load_exam_spec(path: str | Path) -> dict[str, Any]:
    """Carga un archivo YAML o JSON con la especificación del examen."""
    file_path = Path(path)
    if not file_path.is_file():
        raise FileNotFoundError(f"No se encontró el archivo de examen: {file_path}")

    raw = file_path.read_text(encoding="utf-8")
    suffix = file_path.suffix.lower()
    if suffix == ".json":
        data = json.loads(raw)
    elif suffix in {".yaml", ".yml"}:
        data = yaml.safe_load(raw)
    else:
        raise ValueError(
            f"Formato no soportado '{suffix}'. Usa .yaml, .yml o .json "
            "(o sube directamente un .xml / .gift existente)."
        )

    if not isinstance(data, dict):
        raise ValueError("La raíz del archivo de examen debe ser un objeto/diccionario.")

    validate_exam_spec(data)
    return data


def validate_exam_spec(spec: dict[str, Any]) -> None:
    """Valida estructura, tipos de pregunta y fracciones de calificación."""
    preguntas = spec.get("preguntas")
    if not isinstance(preguntas, list) or not preguntas:
        raise ValueError("El examen debe incluir una lista no vacía en 'preguntas'.")

    for idx, q in enumerate(preguntas, start=1):
        if not isinstance(q, dict):
            raise ValueError(f"Pregunta #{idx}: debe ser un diccionario.")
        qtype = str(q.get("tipo", "")).strip().lower()
        if qtype not in SUPPORTED_TYPES:
            raise ValueError(
                f"Pregunta #{idx}: tipo '{qtype}' inválido. "
                f"Soportados: {', '.join(sorted(SUPPORTED_TYPES))}."
            )
        if not q.get("enunciado"):
            raise ValueError(f"Pregunta #{idx}: falta el campo 'enunciado'.")

        if qtype == "multichoice":
            opciones = q.get("opciones") or []
            if len(opciones) < 2:
                raise ValueError(f"Pregunta #{idx} (multichoice): requiere al menos 2 'opciones'.")
            unica = bool(q.get("unica", True))
            fracciones = [float(o.get("fraccion", 0)) for o in opciones]
            if unica and max(fracciones) < 99.9:
                raise ValueError(
                    f"Pregunta #{idx} (multichoice única): debe haber al menos una opción con fraccion=100."
                )
            if not unica:
                positivos = sum(f for f in fracciones if f > 0)
                if not (99.0 <= positivos <= 101.0):
                    raise ValueError(
                        f"Pregunta #{idx} (multichoice múltiple): las fracciones positivas deben sumar 100 "
                        f"(actual: {positivos:.2f})."
                    )
        elif qtype == "truefalse":
            if "correcta" not in q or not isinstance(q["correcta"], bool):
                raise ValueError(f"Pregunta #{idx} (truefalse): requiere 'correcta: true|false'.")
        elif qtype == "shortanswer":
            respuestas = q.get("respuestas") or []
            if not respuestas:
                raise ValueError(f"Pregunta #{idx} (shortanswer): requiere lista 'respuestas'.")
        elif qtype == "numerical":
            respuestas = q.get("respuestas")
            if respuestas is None and "valor" not in q:
                raise ValueError(
                    f"Pregunta #{idx} (numerical): requiere 'valor' (y opcional 'tolerancia') o lista 'respuestas'."
                )
        elif qtype == "matching":
            pares = q.get("pares") or []
            if len(pares) < 2:
                raise ValueError(f"Pregunta #{idx} (matching): requiere al menos 2 'pares'.")


def _set_text_node(parent: etree._Element, tag: str, text: str, fmt: str = "html") -> etree._Element:
    elem = etree.SubElement(parent, tag, format=fmt)
    text_el = etree.SubElement(elem, "text")
    text_el.text = etree.CDATA(text) if fmt == "html" else text
    return elem


def _as_html(text: str) -> str:
    stripped = text.strip()
    if not stripped:
        return ""
    if stripped.startswith("<"):
        return stripped
    return f"<p>{stripped}</p>"


def build_moodle_xml(spec: dict[str, Any]) -> bytes:
    """Construye el documento Moodle XML completo en UTF-8."""
    quiz = etree.Element("quiz")

    categoria = str(spec.get("categoria") or f"$course$/top/{spec.get('titulo', 'Examen')}").strip()
    cat_q = etree.SubElement(quiz, "question", type="category")
    cat_el = etree.SubElement(cat_q, "category")
    etree.SubElement(cat_el, "text").text = categoria
    if spec.get("descripcion"):
        _set_text_node(cat_q, "info", _as_html(str(spec["descripcion"])), fmt="html")

    for idx, q in enumerate(spec["preguntas"], start=1):
        qtype = str(q["tipo"]).strip().lower()
        q_el = etree.SubElement(quiz, "question", type=qtype)

        nombre = str(q.get("nombre") or f"P{idx:02d}")
        name_el = etree.SubElement(q_el, "name")
        etree.SubElement(name_el, "text").text = nombre

        _set_text_node(q_el, "questiontext", _as_html(str(q["enunciado"])), fmt="html")
        _set_text_node(
            q_el,
            "generalfeedback",
            _as_html(str(q.get("retroalimentacion_general") or "")),
            fmt="html",
        )
        etree.SubElement(q_el, "defaultgrade").text = f"{float(q.get('puntuacion', 1.0)):.6f}"
        etree.SubElement(q_el, "penalty").text = f"{float(q.get('penalizacion', 0.3333333)):.7f}"
        etree.SubElement(q_el, "hidden").text = "0"

        if qtype == "multichoice":
            unica = bool(q.get("unica", True))
            barajar = bool(q.get("barajar", True))
            etree.SubElement(q_el, "single").text = "true" if unica else "false"
            etree.SubElement(q_el, "shuffleanswers").text = "true" if barajar else "false"
            etree.SubElement(q_el, "answernumbering").text = str(q.get("numeracion") or "abc")
            _set_text_node(q_el, "correctfeedback", "<p>Respuesta correcta.</p>", fmt="html")
            _set_text_node(
                q_el,
                "partiallycorrectfeedback",
                "<p>Respuesta parcialmente correcta.</p>",
                fmt="html",
            )
            _set_text_node(q_el, "incorrectfeedback", "<p>Respuesta incorrecta.</p>", fmt="html")
            for opt in q["opciones"]:
                frac = float(opt.get("fraccion", 0))
                ans = etree.SubElement(q_el, "answer", fraction=f"{frac:g}", format="html")
                etree.SubElement(ans, "text").text = etree.CDATA(_as_html(str(opt["texto"])))
                _set_text_node(
                    ans,
                    "feedback",
                    _as_html(str(opt.get("retroalimentacion") or "")),
                    fmt="html",
                )

        elif qtype == "truefalse":
            correcta = bool(q["correcta"])
            fb_true = str(q.get("retroalimentacion_verdadero") or "")
            fb_false = str(q.get("retroalimentacion_falso") or "")
            for label, is_right, fb in (
                ("true", correcta, fb_true),
                ("false", not correcta, fb_false),
            ):
                ans = etree.SubElement(
                    q_el,
                    "answer",
                    fraction="100" if is_right else "0",
                    format="moodle_auto_format",
                )
                etree.SubElement(ans, "text").text = label
                _set_text_node(ans, "feedback", _as_html(fb), fmt="html")

        elif qtype == "shortanswer":
            etree.SubElement(q_el, "usecase").text = "1" if q.get("sensible_mayusculas") else "0"
            for item in q["respuestas"]:
                if isinstance(item, str):
                    texto, frac, fb = item, 100.0, ""
                else:
                    texto = str(item["texto"])
                    frac = float(item.get("fraccion", 100.0))
                    fb = str(item.get("retroalimentacion") or "")
                ans = etree.SubElement(
                    q_el, "answer", fraction=f"{frac:g}", format="moodle_auto_format"
                )
                etree.SubElement(ans, "text").text = texto
                _set_text_node(ans, "feedback", _as_html(fb), fmt="html")

        elif qtype == "numerical":
            respuestas = q.get("respuestas")
            if not respuestas:
                respuestas = [
                    {
                        "valor": q["valor"],
                        "tolerancia": q.get("tolerancia", 0),
                        "fraccion": 100,
                        "retroalimentacion": q.get("retroalimentacion") or "",
                    }
                ]
            for item in respuestas:
                frac = float(item.get("fraccion", 100.0))
                ans = etree.SubElement(
                    q_el, "answer", fraction=f"{frac:g}", format="moodle_auto_format"
                )
                etree.SubElement(ans, "text").text = str(item["valor"])
                _set_text_node(
                    ans,
                    "feedback",
                    _as_html(str(item.get("retroalimentacion") or "")),
                    fmt="html",
                )
                etree.SubElement(ans, "tolerance").text = str(item.get("tolerancia", 0))

        elif qtype == "matching":
            etree.SubElement(q_el, "shuffleanswers").text = (
                "true" if bool(q.get("barajar", True)) else "false"
            )
            for pair in q["pares"]:
                subq = etree.SubElement(q_el, "subquestion", format="html")
                etree.SubElement(subq, "text").text = etree.CDATA(_as_html(str(pair["pregunta"])))
                ans = etree.SubElement(subq, "answer")
                etree.SubElement(ans, "text").text = str(pair["respuesta"])

        elif qtype == "essay":
            etree.SubElement(q_el, "responseformat").text = str(
                q.get("formato_respuesta") or "editor"
            )
            etree.SubElement(q_el, "responserequired").text = "1"
            etree.SubElement(q_el, "responsefieldlines").text = str(int(q.get("lineas", 10)))
            etree.SubElement(q_el, "attachments").text = str(int(q.get("adjuntos", 0)))
            etree.SubElement(q_el, "attachmentsrequired").text = "0"
            if q.get("rubrica"):
                _set_text_node(q_el, "graderinfo", _as_html(str(q["rubrica"])), fmt="html")

    return etree.tostring(
        quiz,
        pretty_print=True,
        xml_declaration=True,
        encoding="UTF-8",
    )


def _escape_gift(text: str) -> str:
    clean = text.replace("\\", "\\\\")
    return _GIFT_ESCAPE_RE.sub(lambda m: "\\n" if m.group(1) == "\n" else f"\\{m.group(1)}", clean)


def build_moodle_gift(spec: dict[str, Any]) -> str:
    """Construye la representación GIFT del examen (compatible con Moodle)."""
    categoria = str(spec.get("categoria") or f"$course$/top/{spec.get('titulo', 'Examen')}").strip()
    blocks: list[str] = [f"// Generado por Agente Moodle\n$CATEGORY: {categoria}"]

    for idx, q in enumerate(spec["preguntas"], start=1):
        qtype = str(q["tipo"]).strip().lower()
        nombre = _escape_gift(str(q.get("nombre") or f"P{idx:02d}"))
        enunciado = _escape_gift(str(q["enunciado"]).strip())
        header = f"::{nombre}::[html]{enunciado}"

        if qtype == "multichoice":
            unica = bool(q.get("unica", True))
            lines = [f"{header} {{"]
            for opt in q["opciones"]:
                frac = float(opt.get("fraccion", 0))
                txt = _escape_gift(str(opt["texto"]).strip())
                fb = str(opt.get("retroalimentacion") or "").strip()
                fb_part = f" #{_escape_gift(fb)}" if fb else ""
                if unica and frac >= 99.9:
                    lines.append(f"  ={txt}{fb_part}")
                elif unica and frac == 0:
                    lines.append(f"  ~{txt}{fb_part}")
                else:
                    lines.append(f"  ~%{frac:g}%{txt}{fb_part}")
            lines.append("}")
            blocks.append("\n".join(lines))

        elif qtype == "truefalse":
            val = "TRUE" if bool(q["correcta"]) else "FALSE"
            blocks.append(f"{header} {{{val}}}")

        elif qtype == "shortanswer":
            lines = [f"{header} {{"]
            for item in q["respuestas"]:
                if isinstance(item, str):
                    lines.append(f"  ={_escape_gift(item)}")
                else:
                    frac = float(item.get("fraccion", 100))
                    txt = _escape_gift(str(item["texto"]))
                    if frac >= 99.9:
                        lines.append(f"  ={txt}")
                    else:
                        lines.append(f"  =%{frac:g}%{txt}")
            lines.append("}")
            blocks.append("\n".join(lines))

        elif qtype == "numerical":
            respuestas = q.get("respuestas") or [
                {"valor": q["valor"], "tolerancia": q.get("tolerancia", 0), "fraccion": 100}
            ]
            entries = []
            for item in respuestas:
                val = item["valor"]
                tol = item.get("tolerancia", 0)
                frac = float(item.get("fraccion", 100))
                prefix = "=" if frac >= 99.9 else f"=%{frac:g}%"
                entries.append(f"{prefix}{val}:{tol}")
            blocks.append(f"{header} {{#" + " ".join(entries) + "}")

        elif qtype == "matching":
            lines = [f"{header} {{"]
            for pair in q["pares"]:
                lines.append(
                    f"  ={_escape_gift(str(pair['pregunta']))} -> {_escape_gift(str(pair['respuesta']))}"
                )
            lines.append("}")
            blocks.append("\n".join(lines))

        elif qtype == "essay":
            blocks.append(f"{header} {{}}")

    return "\n\n".join(blocks) + "\n"


def export_exam(
    source_path: str | Path,
    output_dir: str | Path | None = None,
    fmt: str = "xml",
) -> ExamSummary:
    """Valida y exporta un examen YAML/JSON a Moodle XML, GIFT o ambos."""
    src = Path(source_path).resolve()
    spec = load_exam_spec(src)

    out_dir = Path(output_dir).resolve() if output_dir else src.parent
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = src.stem

    fmt_clean = fmt.strip().lower()
    if fmt_clean not in {"xml", "gift", "both"}:
        raise ValueError("Formato inválido. Usa 'xml', 'gift' o 'both'.")

    xml_path: Path | None = None
    gift_path: Path | None = None

    if fmt_clean in {"xml", "both"}:
        xml_path = out_dir / f"{stem}.moodle.xml"
        xml_path.write_bytes(build_moodle_xml(spec))

    if fmt_clean in {"gift", "both"}:
        gift_path = out_dir / f"{stem}.gift"
        gift_path.write_text(build_moodle_gift(spec), encoding="utf-8")

    total_points = sum(float(q.get("puntuacion", 1.0)) for q in spec["preguntas"])
    categoria = str(spec.get("categoria") or f"$course$/top/{spec.get('titulo', stem)}").strip()

    return ExamSummary(
        titulo=str(spec.get("titulo") or stem),
        categoria=categoria,
        total_preguntas=len(spec["preguntas"]),
        puntuacion_total=total_points,
        xml_path=xml_path,
        gift_path=gift_path,
    )
