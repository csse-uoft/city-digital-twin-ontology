#!/usr/bin/env python3
"""
Toronto Police Service historical neighbourhood crime -> RDF/Turtle generator.

Purpose
-------
Reconstruct the historical Toronto Police Service neighbourhood crime-statistics
dataset described in the City Digital Twin manual.

Expected source file
--------------------
Neighbourhood_Crime_Rates.csv

The historical file should contain:
- 140 neighbourhoods
- HoodID values 001-140
- HoodName
- annual crime counts and rates for 2014-2021

Outputs
-------
- Toronto_Police_Crime.ttl
- Toronto_Police_Crime_validation.txt

Install once
------------
pip install pandas rdflib

Run
---
Place this script beside Neighbourhood_Crime_Rates.csv and run:

    python Toronto_Police_Crime.py

Notes on compatibility
----------------------
1. This script links crime indicators to the historical Toronto neighbourhood
   instances used by the rebuilt administrative-area mapping:

       http://ontology.eil.utoronto.ca/Toronto/Toronto#neighborhood1
       ...
       http://ontology.eil.utoronto.ca/Toronto/Toronto#neighborhood140

   If your GraphDB uses a different URI spelling, change
   NEIGHBOURHOOD_URI_TEMPLATE below before importing the TTL.

2. Anderson's manual explicitly gives "AssualtCrime2016" (misspelled
   "Assualt"). The script preserves that legacy spelling in the RDF class
   names for compatibility with the documented mapping.

3. The manual documents:
   - crime indicator classes as subclasses of ISO/IEC 21972 Indicator
   - crime:hasLocation
   - crime:hasTime
   - iso21972:value -> iso21972:Measure
   - iso21972:numerical_value
   - crime:crime_per_100k as the rate unit

   The source CSV also contains rate columns, so this generator creates both:
   - annual count indicators
   - annual rate-per-100,000 indicators

4. The manual mentions iso21972:cardinality_of as an optional population
   relationship. The historical CSV does not contain reliable annual
   neighbourhood population values for every year 2014-2021, so this script
   does NOT invent those population instances.

5. The exact legacy URI names for every non-assault crime class were not
   recoverable from the available manual. They are therefore centralized in
   CRIME_TYPES below so they can be corrected easily if the original ontology
   or TTL is later recovered.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path
from typing import Dict, List, Tuple

import pandas as pd
from rdflib import Graph, Literal, Namespace, RDF, RDFS, OWL
from rdflib.namespace import XSD


# =============================================================================
# PATHS
# =============================================================================

PROJECT_DIR = Path(__file__).resolve().parent

INPUT_CSV = PROJECT_DIR / "Neighbourhood_Crime_Rates.csv"
OUTPUT_TTL = PROJECT_DIR / "Toronto_Police_Crime.ttl"
OUTPUT_VALIDATION = PROJECT_DIR / "Toronto_Police_Crime_validation.txt"


# =============================================================================
# NAMESPACES
# =============================================================================

CRIME = Namespace("http://ontology.eil.utoronto.ca/CKGN/Crime#")
TORONTO = Namespace("http://ontology.eil.utoronto.ca/Toronto/Toronto#")
ISO21972 = Namespace("http://ontology.eil.utoronto.ca/ISO21972/iso21972#")
TIME = Namespace("http://www.w3.org/2006/time#")


# =============================================================================
# SETTINGS
# =============================================================================

YEARS = list(range(2014, 2022))

# Matches the historical admin-area rebuild currently used in the CDT work.
# Example: HoodID 139 -> toronto:neighborhood139
NEIGHBOURHOOD_URI_TEMPLATE = "neighborhood{id}"

# Legacy/manual-compatible crime class stems.
#
# csv_count_prefix:
#     Prefix used in Neighbourhood_Crime_Rates.csv for annual count columns.
#
# csv_rate_prefix:
#     Prefix used in the CSV for annual rate columns.
#
# rdf_class_stem:
#     Stem used to build RDF classes:
#       crime:{rdf_class_stem}{year}
#       crime:{rdf_class_stem}Rate{year}
#
# Important:
# The manual spells Assault as "AssualtCrime2016". We preserve that spelling.
CRIME_TYPES: Dict[str, Dict[str, str]] = {
    "assault": {
        "csv_count_prefix": "Assault_",
        "csv_rate_prefix": "Assault_Rate",
        "rdf_class_stem": "AssualtCrime",
    },
    "auto_theft": {
        "csv_count_prefix": "AutoTheft_",
        "csv_rate_prefix": "AutoTheft_Rate",
        "rdf_class_stem": "AutoTheftCrime",
    },
    "break_and_enter": {
        "csv_count_prefix": "BreakAndEnter_",
        "csv_rate_prefix": "BreakAndEnter_Rate",
        "rdf_class_stem": "BreakAndEnterCrime",
    },
    "robbery": {
        "csv_count_prefix": "Robbery_",
        # Historical CSV has an inconsistent 2015 header; handled below.
        "csv_rate_prefix": "Robbery_Rate",
        "rdf_class_stem": "RobberyCrime",
    },
    "theft_over": {
        "csv_count_prefix": "TheftOver_",
        "csv_rate_prefix": "TheftOver_Rate",
        "rdf_class_stem": "TheftOverCrime",
    },
    "homicide": {
        "csv_count_prefix": "Homicide_",
        "csv_rate_prefix": "Homicide_Rate",
        "rdf_class_stem": "HomicideCrime",
    },
    "shooting": {
        "csv_count_prefix": "Shootings_",
        # Historical CSV uses Shooting_Rate2014 but Shootings_Rate2015+.
        "csv_rate_prefix": "Shootings_Rate",
        "rdf_class_stem": "ShootingCrime",
    },
    "theft_from_motor_vehicle": {
        "csv_count_prefix": "TheftfromMotorVehicle_",
        "csv_rate_prefix": "TheftfromMotorVehicle_Rate",
        "rdf_class_stem": "TheftFromMotorVehicleCrime",
    },
}


# =============================================================================
# COLUMN HELPERS
# =============================================================================

def count_column(config: Dict[str, str], year: int) -> str:
    return f"{config['csv_count_prefix']}{year}"


def rate_column(crime_key: str, config: Dict[str, str], year: int) -> str:
    """
    Return the exact historical CSV rate column name.

    The old TPS CSV contains two naming inconsistencies:
    - Robbery 2015: RobberyRate_2015
    - Shooting 2014: Shooting_Rate2014
    """
    if crime_key == "robbery" and year == 2015:
        return "RobberyRate_2015"

    if crime_key == "shooting" and year == 2014:
        return "Shooting_Rate2014"

    return f"{config['csv_rate_prefix']}{year}"


def expected_columns() -> List[str]:
    cols = ["HoodName", "HoodID"]

    for crime_key, config in CRIME_TYPES.items():
        for year in YEARS:
            cols.append(count_column(config, year))
            cols.append(rate_column(crime_key, config, year))

    return cols


# =============================================================================
# SOURCE VALIDATION
# =============================================================================

def load_and_validate_source(path: Path) -> pd.DataFrame:
    if not path.exists():
        raise FileNotFoundError(
            f"Could not find the historical TPS CSV:\n{path}\n\n"
            "Place Neighbourhood_Crime_Rates.csv in the same folder as this script."
        )

    df = pd.read_csv(path, dtype={"HoodID": str})

    missing = [col for col in expected_columns() if col not in df.columns]
    if missing:
        raise ValueError(
            "The CSV does not match the expected historical 140-neighbourhood schema.\n"
            "Missing columns:\n- " + "\n- ".join(missing)
        )

    if len(df) != 140:
        raise ValueError(
            f"Expected 140 historical Toronto neighbourhood rows, found {len(df)}."
        )

    # Normalize IDs such as "097" while preserving their meaning.
    df["HoodID"] = df["HoodID"].astype(str).str.strip()

    numeric_ids = []
    for value in df["HoodID"]:
        try:
            numeric_ids.append(int(value))
        except ValueError as exc:
            raise ValueError(f"Invalid HoodID value: {value!r}") from exc

    if len(set(numeric_ids)) != 140:
        raise ValueError(
            f"Expected 140 unique HoodID values, found {len(set(numeric_ids))}."
        )

    if set(numeric_ids) != set(range(1, 141)):
        missing_ids = sorted(set(range(1, 141)) - set(numeric_ids))
        extra_ids = sorted(set(numeric_ids) - set(range(1, 141)))
        raise ValueError(
            "Historical HoodID set is not exactly 1-140.\n"
            f"Missing IDs: {missing_ids}\n"
            f"Extra IDs: {extra_ids}"
        )

    return df


# =============================================================================
# RDF HELPERS
# =============================================================================

def add_bindings(graph: Graph) -> None:
    graph.bind("crime", CRIME)
    graph.bind("toronto", TORONTO)
    graph.bind("iso21972", ISO21972)
    graph.bind("time", TIME)
    graph.bind("rdf", RDF)
    graph.bind("rdfs", RDFS)
    graph.bind("owl", OWL)
    graph.bind("xsd", XSD)


def add_year_intervals(graph: Graph) -> None:
    """
    Add one OWL-Time interval for each year.

    Crime indicators use crime:hasTime to point to these intervals.
    """
    for year in YEARS:
        interval = CRIME[f"crime{year}DateTimeInterval"]
        start = CRIME[f"crime{year}Start"]
        end = CRIME[f"crime{year}End"]

        graph.add((interval, RDF.type, TIME.DateTimeInterval))
        graph.add((interval, RDF.type, OWL.NamedIndividual))
        graph.add((interval, TIME.hasBeginning, start))
        graph.add((interval, TIME.hasEnd, end))

        graph.add((start, RDF.type, TIME.Instant))
        graph.add(
            (
                start,
                TIME.inXSDDateTimeStamp,
                Literal(
                    f"{year}-01-01T00:00:00Z",
                    datatype=XSD.dateTimeStamp,
                ),
            )
        )

        graph.add((end, RDF.type, TIME.Instant))
        graph.add(
            (
                end,
                TIME.inXSDDateTimeStamp,
                Literal(
                    f"{year}-12-31T23:59:59Z",
                    datatype=XSD.dateTimeStamp,
                ),
            )
        )


def add_schema(graph: Graph) -> None:
    """
    Add the small amount of schema required by this generated crime graph.
    """
    graph.add((CRIME.hasLocation, RDF.type, RDF.Property))
    graph.add((CRIME.hasTime, RDF.type, RDF.Property))

    # Manual-listed rate unit.
    graph.add((CRIME.crime_per_100k, RDF.type, ISO21972.Unit_of_measure))
    graph.add(
        (
            CRIME.crime_per_100k,
            RDFS.label,
            Literal("crimes per 100,000 people"),
        )
    )

    for config in CRIME_TYPES.values():
        stem = config["rdf_class_stem"]

        for year in YEARS:
            count_class = CRIME[f"{stem}{year}"]
            rate_class = CRIME[f"{stem}Rate{year}"]

            graph.add((count_class, RDF.type, OWL.Class))
            graph.add((count_class, RDFS.subClassOf, ISO21972.Indicator))

            graph.add((rate_class, RDF.type, OWL.Class))
            graph.add((rate_class, RDFS.subClassOf, ISO21972.Indicator))


def clean_number(value, *, integer: bool):
    if pd.isna(value):
        return None

    if integer:
        # Count fields should be integral even if pandas reads them as floats.
        number = float(value)
        if not number.is_integer():
            raise ValueError(f"Expected integer crime count, found {value!r}.")
        return int(number)

    return float(value)


def make_neighbourhood_uri(hood_id: int):
    return TORONTO[NEIGHBOURHOOD_URI_TEMPLATE.format(id=hood_id)]


def add_indicator(
    graph: Graph,
    *,
    hood_id: int,
    class_uri,
    instance_name: str,
    measure_name: str,
    year: int,
    value,
    rate: bool,
) -> None:
    indicator = CRIME[instance_name]
    measure = CRIME[measure_name]
    neighbourhood = make_neighbourhood_uri(hood_id)
    interval = CRIME[f"crime{year}DateTimeInterval"]

    graph.add((indicator, RDF.type, class_uri))
    graph.add((indicator, RDF.type, OWL.NamedIndividual))
    graph.add((indicator, CRIME.hasLocation, neighbourhood))
    graph.add((indicator, CRIME.hasTime, interval))
    graph.add((indicator, ISO21972.value, measure))

    graph.add((measure, RDF.type, ISO21972.Measure))
    graph.add((measure, RDF.type, OWL.NamedIndividual))

    if rate:
        graph.add(
            (
                measure,
                ISO21972.numerical_value,
                Literal(float(value), datatype=XSD.double),
            )
        )
        graph.add((measure, ISO21972.hasUnit, CRIME.crime_per_100k))
    else:
        graph.add(
            (
                measure,
                ISO21972.numerical_value,
                Literal(int(value), datatype=XSD.integer),
            )
        )


# =============================================================================
# GRAPH GENERATION
# =============================================================================

def build_graph(df: pd.DataFrame) -> Tuple[Graph, Dict[str, int]]:
    graph = Graph()
    add_bindings(graph)
    add_schema(graph)
    add_year_intervals(graph)

    stats = {
        "count_indicators": 0,
        "rate_indicators": 0,
        "count_values_missing": 0,
        "rate_values_missing": 0,
    }

    # Sort numerically by historical neighbourhood ID for deterministic output.
    work = df.copy()
    work["_hood_int"] = work["HoodID"].astype(int)
    work = work.sort_values("_hood_int")

    for _, row in work.iterrows():
        hood_id = int(row["_hood_int"])

        for crime_key, config in CRIME_TYPES.items():
            stem = config["rdf_class_stem"]

            for year in YEARS:
                # -------------------------------------------------------------
                # Annual count indicator
                # -------------------------------------------------------------
                c_col = count_column(config, year)
                count_value = clean_number(row[c_col], integer=True)

                if count_value is None:
                    stats["count_values_missing"] += 1
                else:
                    count_class = CRIME[f"{stem}{year}"]
                    base = f"neighborhood{hood_id}{stem}{year}"

                    add_indicator(
                        graph,
                        hood_id=hood_id,
                        class_uri=count_class,
                        instance_name=base,
                        measure_name=f"{base}Measure",
                        year=year,
                        value=count_value,
                        rate=False,
                    )
                    stats["count_indicators"] += 1

                # -------------------------------------------------------------
                # Annual rate-per-100,000 indicator
                # -------------------------------------------------------------
                r_col = rate_column(crime_key, config, year)
                rate_value = clean_number(row[r_col], integer=False)

                if rate_value is None:
                    stats["rate_values_missing"] += 1
                else:
                    rate_class = CRIME[f"{stem}Rate{year}"]
                    base = f"neighborhood{hood_id}{stem}Rate{year}"

                    add_indicator(
                        graph,
                        hood_id=hood_id,
                        class_uri=rate_class,
                        instance_name=base,
                        measure_name=f"{base}Measure",
                        year=year,
                        value=rate_value,
                        rate=True,
                    )
                    stats["rate_indicators"] += 1

    return graph, stats


# =============================================================================
# VALIDATION
# =============================================================================

def graph_numerical_value(graph: Graph, indicator):
    measures = list(graph.objects(indicator, ISO21972.value))
    if len(measures) != 1:
        return None

    values = list(graph.objects(measures[0], ISO21972.numerical_value))
    if len(values) != 1:
        return None

    return values[0].toPython()


def validation_text(
    graph: Graph,
    df: pd.DataFrame,
    stats: Dict[str, int],
) -> str:
    expected_each = 140 * len(CRIME_TYPES) * len(YEARS)
    expected_total = expected_each * 2

    # Core integrity counts.
    indicator_subjects = set()

    for config in CRIME_TYPES.values():
        stem = config["rdf_class_stem"]
        for year in YEARS:
            for class_uri in (
                CRIME[f"{stem}{year}"],
                CRIME[f"{stem}Rate{year}"],
            ):
                indicator_subjects.update(graph.subjects(RDF.type, class_uri))

    with_location = {
        s for s in indicator_subjects
        if any(graph.objects(s, CRIME.hasLocation))
    }
    with_time = {
        s for s in indicator_subjects
        if any(graph.objects(s, CRIME.hasTime))
    }
    with_value = {
        s for s in indicator_subjects
        if any(graph.objects(s, ISO21972.value))
    }

    measures = set(graph.subjects(RDF.type, ISO21972.Measure))
    measures_with_number = {
        m for m in measures
        if next(graph.objects(m, ISO21972.numerical_value), None) is not None
    }

    # Spot check: Scarborough Village (139), Assault, 2016.
    source_row = df[df["HoodID"].astype(int) == 139].iloc[0]
    source_count = int(float(source_row["Assault_2016"]))
    source_rate = float(source_row["Assault_Rate2016"])

    count_indicator = CRIME["neighborhood139AssualtCrime2016"]
    rate_indicator = CRIME["neighborhood139AssualtCrimeRate2016"]

    rdf_count = graph_numerical_value(graph, count_indicator)
    rdf_rate = graph_numerical_value(graph, rate_indicator)

    warnings: List[str] = []

    if stats["count_indicators"] != expected_each:
        warnings.append(
            f"Expected {expected_each} count indicators, "
            f"generated {stats['count_indicators']}."
        )

    if stats["rate_indicators"] != expected_each:
        warnings.append(
            f"Expected {expected_each} rate indicators, "
            f"generated {stats['rate_indicators']}."
        )

    if len(indicator_subjects) != expected_total:
        warnings.append(
            f"Expected {expected_total} total indicator instances, "
            f"found {len(indicator_subjects)}."
        )

    if len(with_location) != len(indicator_subjects):
        warnings.append("At least one indicator is missing crime:hasLocation.")

    if len(with_time) != len(indicator_subjects):
        warnings.append("At least one indicator is missing crime:hasTime.")

    if len(with_value) != len(indicator_subjects):
        warnings.append("At least one indicator is missing iso21972:value.")

    if len(measures) != len(indicator_subjects):
        warnings.append(
            "Number of measures does not equal number of indicators."
        )

    if len(measures_with_number) != len(measures):
        warnings.append(
            "At least one measure is missing iso21972:numerical_value."
        )

    if rdf_count != source_count:
        warnings.append(
            "Scarborough Village Assault 2016 count spot check failed: "
            f"CSV={source_count}, RDF={rdf_count}."
        )

    if rdf_rate is None or not math.isclose(
        float(rdf_rate),
        source_rate,
        rel_tol=1e-12,
        abs_tol=1e-12,
    ):
        warnings.append(
            "Scarborough Village Assault 2016 rate spot check failed: "
            f"CSV={source_rate}, RDF={rdf_rate}."
        )

    lines = [
        "Toronto Police Crime RDF - Validation",
        "=====================================",
        "",
        "Source",
        "------",
        f"CSV: {INPUT_CSV.name}",
        f"Rows: {len(df)}",
        f"Unique HoodIDs: {df['HoodID'].astype(int).nunique()}",
        f"Historical HoodID range: "
        f"{df['HoodID'].astype(int).min()}-{df['HoodID'].astype(int).max()}",
        f"Years: {YEARS[0]}-{YEARS[-1]}",
        f"Crime categories: {len(CRIME_TYPES)}",
        "",
        "Generated indicators",
        "--------------------",
        f"Count indicators:          {stats['count_indicators']}",
        f"Rate indicators:           {stats['rate_indicators']}",
        f"Total indicator instances: {len(indicator_subjects)}",
        f"Indicators with location:  {len(with_location)}",
        f"Indicators with time:      {len(with_time)}",
        f"Indicators with value:     {len(with_value)}",
        "",
        "Measures",
        "--------",
        f"Measure instances:         {len(measures)}",
        f"Measures with number:      {len(measures_with_number)}",
        "",
        "Missing source values",
        "---------------------",
        f"Missing count values:      {stats['count_values_missing']}",
        f"Missing rate values:       {stats['rate_values_missing']}",
        "",
        "Spot check",
        "----------",
        "Neighbourhood: Scarborough Village (HoodID 139)",
        "Metric: Assault 2016",
        f"CSV count: {source_count}",
        f"RDF count: {rdf_count}",
        f"CSV rate:  {source_rate}",
        f"RDF rate:  {rdf_rate}",
        "",
        "Neighbourhood URI pattern",
        "-------------------------",
        f"Template: {NEIGHBOURHOOD_URI_TEMPLATE}",
        "Example HoodID 139:",
        str(make_neighbourhood_uri(139)),
        "",
        "Important compatibility note",
        "----------------------------",
        "The crime-class URI stems other than the documented legacy spelling",
        "'AssualtCrime' are centralized in CRIME_TYPES so they can be updated",
        "easily if Anderson's original crime ontology/TTL is later recovered.",
        "",
        f"Total RDF triples: {len(graph)}",
    ]

    if warnings:
        lines += ["", "WARNINGS", "--------"]
        lines += [f"- {warning}" for warning in warnings]
    else:
        lines += [
            "",
            "RESULT",
            "------",
            "All source-schema and generated-graph validation checks passed.",
        ]

    return "\n".join(lines)


# =============================================================================
# MAIN
# =============================================================================

def main() -> None:
    print()
    print("Toronto Police Historical Crime RDF Generator")
    print("=============================================")
    print()
    print("Project folder:", PROJECT_DIR)
    print("Input CSV:     ", INPUT_CSV)
    print()

    print("Loading and validating source CSV...")
    df = load_and_validate_source(INPUT_CSV)

    print(f"Source rows: {len(df)}")
    print("Building RDF graph...")
    graph, stats = build_graph(df)

    print("Serializing Turtle...")
    graph.serialize(destination=OUTPUT_TTL, format="turtle")

    report = validation_text(graph, df, stats)
    OUTPUT_VALIDATION.write_text(report, encoding="utf-8")

    print()
    print(report)
    print()
    print("Files created:")
    print("TTL:       ", OUTPUT_TTL)
    print("Validation:", OUTPUT_VALIDATION)
    print()
    print("Done.")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print()
        print("ERROR")
        print("-----")
        print(exc)
        print()
        print("The script stopped before writing the final output.")
        sys.exit(1)
