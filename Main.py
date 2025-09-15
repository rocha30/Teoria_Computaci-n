#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import argparse
import re
import sys
from collections import defaultdict
from itertools import chain, combinations

# ==========
# Utilidades
# ==========

ARROW_RE = r'(?:->|→)'
NT = r'[A-Z]'                 # No terminal: 1 mayúscula
T = r'[a-z0-9]'               # Terminal: 1 minúscula o dígito
SYMBOL = rf'(?:{NT}|{T})'     # Símbolo permitido en RHS
EPS = 'ε'

# Línea válida: S -> cuerpo ( | cuerpo )*
LINE_RE = re.compile(
    rf'^\s*({NT})\s*{ARROW_RE}\s*(.+?)\s*$'
)

# Cada alternativa debe ser: uno o más símbolos pegados, o ε exactamente
ALT_RE = re.compile(
    rf'^(?:{SYMBOL}+|{EPS})$'
)

def powerset(iterable):
    """Retorna todas las combinaciones (subconjuntos) de iterable."""
    s = list(iterable)
    return chain.from_iterable(combinations(s, r) for r in range(len(s)+1))


# =====================
# Lectura y validación
# =====================

def parse_grammar(text_lines):
    """
    Retorna:
      start: NT inicial (primero visto),
      nts: set de no terminales,
      prods: dict[NT] -> set[tuple[str]]  (cada RHS es tupla de símbolos)
    Lanza ValueError si hay línea inválida.
    """
    prods = defaultdict(set)
    nts = set()
    start = None

    for lineno, raw in enumerate(text_lines, start=1):
        if not raw.strip():
            continue
        m = LINE_RE.match(raw)
        if not m:
            raise ValueError(f"Línea {lineno}: formato inválido. Se esperaba 'A -> ...'. Recibido: {raw.strip()}")

        left, right = m.group(1), m.group(2)
        if start is None:
            start = left
        nts.add(left)

        # Separar alternativas por |
        alts = [alt.strip().replace(' ', '') for alt in right.split('|')]
        for alt in alts:
            if not ALT_RE.match(alt):
                raise ValueError(
                    f"Línea {lineno}: alternativa inválida '{alt}'. "
                    f"Cada alternativa debe ser ε o una cadena de símbolos en [{NT} o {T}]."
                )

            if alt == EPS:
                prods[left].add((EPS,))
            else:
                # Convertir cadena pegada en tupla de símbolos individuales
                prods[left].add(tuple(alt))

    return start, nts, prods


def read_grammar_file(path):
    with open(path, 'r', encoding='utf-8') as f:
        return parse_grammar(f.readlines())


# =============================
# Eliminación de ε-producciones
# =============================

def compute_nullable(nts, prods, verbose=True):
    """
    Fija de anulables clásica:
      - Si A -> ε, A es anulable
      - Si A -> X1...Xk y todos Xi anulables, A anulable
    """
    nullable = set()
    changed = True

    if verbose:
        print("== Paso 1: Encontrar símbolos anulables (nullable)")

    while changed:
        changed = False
        for A in nts:
            if A in nullable:
                continue
            for rhs in prods.get(A, set()):
                if rhs == (EPS,):
                    nullable.add(A)
                    changed = True
                    break
                # rhs es tupla de símbolos; todos deben ser NT anulables
                if all((sym in nullable) for sym in rhs if sym.isupper()):
                    # OJO: si aparece terminal en rhs, no puede ser anulable
                    if all(sym.isupper() for sym in rhs):  # solo NTs
                        nullable.add(A)
                        changed = True
                        break

    if verbose:
        print("  Anulables =", sorted(nullable) if nullable else "∅")
        print()
    return nullable


def remove_epsilon_productions(start, nts, prods, preserve_start_epsilon=True, verbose=True):
    """
    Genera nueva gramática sin producciones ε,
    preservando (opcional) S -> ε si S es anulable (lenguaje incluye cadena vacía).
    """
    if verbose:
        print("== Paso 2: Remover producciones-ε y generar nuevas producciones")

    nullable = compute_nullable(nts, prods, verbose=False)

    new_prods = defaultdict(set)

    # Para cada A -> α, si α contiene ocurrencias de NT anulables,
    # generamos todas las variantes omitiendo subconjuntos de esas ocurrencias.
    for A in nts:
        for rhs in prods.get(A, set()):

            if rhs == (EPS,):
                # Se eliminarán salvo el caso S y preserve_start_epsilon
                continue

            # posiciones de NT anulables en rhs
            nullable_positions = [i for i, sym in enumerate(rhs) if sym in nullable and sym.isupper()]

            # Generar todas las variantes posibles removiendo subconjuntos de esas posiciones
            variants = set()
            for subset in powerset(nullable_positions):
                if not subset:
                    variants.add(rhs)
                    continue
                # Construir variante omitiendo índices de subset
                candidate = tuple(sym for i, sym in enumerate(rhs) if i not in subset)
                if len(candidate) == 0:
                    # Vacío: permitir solo si A es start y flag lo permite
                    if A == start and preserve_start_epsilon:
                        variants.add((EPS,))
                else:
                    variants.add(candidate)

            for v in variants:
                new_prods[A].add(v)

    # Si antes S -> ε y preserve_start_epsilon, asegúralo explícitamente
    if preserve_start_epsilon and start in nullable:
        new_prods[start].add((EPS,))

    # Limpieza: quitar ε que no sea (permitido) en start
    if not preserve_start_epsilon:
        for A in list(new_prods.keys()):
            new_prods[A] = {rhs for rhs in new_prods[A] if rhs != (EPS,)}

    if verbose:
        # Mostrar diferencias
        print(f"  Símbolos anulables: {sorted(nullable) if nullable else '∅'}\n")
        print("  Producciones originales:")
        pretty_print_prods(prods)
        print("\n  Producciones nuevas (sin ε, con variantes generadas):")
        pretty_print_prods(new_prods)
        print()

    return start, nts, new_prods, nullable


# ===============
# Pretty printing
# ===============

def pretty_rhs(rhs):
    if rhs == (EPS,):
        return EPS
    return ''.join(rhs)

def pretty_print_prods(prods):
    for A in sorted(prods.keys()):
        bodies = ' | '.join(pretty_rhs(rhs) for rhs in sorted(prods[A]))
        print(f"    {A} -> {bodies}")


# =====
# CLI
# =====

def main():
    parser = argparse.ArgumentParser(
        description="Eliminación de producciones-ε en CFGs (Laboratorio 7)"
    )
    parser.add_argument("files", nargs="+", help="Archivos de gramática (.txt)")
    parser.add_argument(
        "--no-preserve-start-epsilon",
        action="store_true",
        help="No conservar S -> ε aunque S sea anulable"
    )
    args = parser.parse_args()

    for path in args.files:
        print("="*80)
        print(f"Archivo: {path}")
        print("="*80)

        try:
            start, nts, prods = read_grammar_file(path)
        except Exception as e:
            print(f"[ERROR] Validación falló: {e}")
            sys.exit(1)

        print("\nGramática válida. Start =", start)
        print("Producciones leídas:")
        pretty_print_prods(prods)
        print()

        preserve = not args.no_preserve_start_epsilon
        _, _, newp, nullable = remove_epsilon_productions(
            start, nts, prods,
            preserve_start_epsilon=preserve,
            verbose=True
        )

        print("== Resultado FINAL ==")
        pretty_print_prods(newp)
        print()

        # Sugerencia: marcar en consola las líneas que cambiaron
        print("== Resumen para el reporte ==")
        if nullable:
            print("  • Símbolos anulables:", ", ".join(sorted(nullable)))
        else:
            print("  • No hay símbolos anulables.")
        print("  • Gramática sin ε-producciones mostrada arriba.\n")

if __name__ == "__main__":
    main()
