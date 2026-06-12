"""
================================================================================
 ADAS ULTIMATE LAB – TEACHER GRADER
 Secure Decryption, Telemetry Parsing & Auto-Grading Tool
================================================================================
 Usage:
   python teacher_grader.py [--folder <path>] [--output <report.csv>]

 The grader will:
   1. Scan the target folder for all *.dat student log files.
   2. Decrypt each file using the shared Fernet key.
   3. Evaluate every grading criterion defined in GRADE_CRITERIA.
   4. Write a detailed CSV grading report.
   5. Print a colour-coded summary table to the terminal.
================================================================================
 DEPENDENCIES:
   pip install cryptography pandas tabulate
================================================================================
"""

# =============================================================================
# IMPORTS
# =============================================================================

import os
import sys
import json
import math
import zlib
import base64
import argparse
import csv
from datetime import datetime
from pathlib import Path

try:
    from cryptography.fernet import Fernet, InvalidToken
    CRYPTO_AVAILABLE = True
except ImportError:
    CRYPTO_AVAILABLE = False
    print("[WARN] cryptography not installed – using zlib+base64 fallback.")

try:
    import pandas as pd
    PANDAS_AVAILABLE = True
except ImportError:
    PANDAS_AVAILABLE = False
    print("[WARN] pandas not installed – CSV will be written manually.")

try:
    from tabulate import tabulate
    TABULATE_AVAILABLE = True
except ImportError:
    TABULATE_AVAILABLE = False


# =============================================================================
# SHARED CONFIGURATION  (must match adas_student_lab.py)
# =============================================================================

# !! KEEP THIS KEY SECURE – distribute teacher_grader.py as a compiled .pyc !!
_FERNET_KEY = b'ZmDfcTF7_60GrrY167zsiPFOSvpmlskzIpjrp38Mi8U='

# Maximum score per criterion (total per experiment = 100)
MAX_SCORE_PER_EXP = 100


# =============================================================================
# GRADING CRITERIA TABLE
# All 30 experiments with:
#   - 'criteria':  list of dicts defining pass/fail rules
#   - 'weights':   partial credit weights per criterion (must sum to 100)
# =============================================================================

GRADE_CRITERIA = {
    1: {
        "name": "AEB – Automatic Emergency Braking",
        "criteria": [
            {"key": "collision",            "op": "eq",  "value": False,  "label": "No Collision",           "weight": 60},
            {"key": "stopping_distance_m",  "op": "gt",  "value": 1.0,    "label": "Stopping dist >1.0m",    "weight": 40},
        ],
    },
    2: {
        "name": "ACC – Adaptive Cruise Control (PID)",
        "criteria": [
            {"key": "max_overshoot_distance_m", "op": "lt", "value": 3.0, "label": "Overshoot <3.0m",        "weight": 100},
        ],
    },
    3: {
        "name": "LKA – Lane Keeping Assist",
        "criteria": [
            {"key": "max_lateral_error_m",  "op": "lt",  "value": 0.8,   "label": "Lateral err <0.8m",       "weight": 100},
        ],
    },
    4: {
        "name": "Auto Parking – FSM Reversing",
        "criteria": [
            {"key": "final_heading_error_deg", "op": "lt", "value": 5.0, "label": "Heading err <5 deg",       "weight": 100},
        ],
    },
    5: {
        "name": "TSR – Traffic Sign Recognition",
        "criteria": [
            {"key": "red_light_violation",  "op": "eq",  "value": False,  "label": "No Red-Light Violation",  "weight": 100},
        ],
    },
    6: {
        "name": "BSM – Blind Spot Monitoring",
        "criteria": [
            {"key": "unsafe_steering_overrides", "op": "eq", "value": 0, "label": "No Unsafe Overrides",      "weight": 100},
        ],
    },
    7: {
        "name": "EKF Localization – GPS Loss Recovery",
        "criteria": [
            {"key": "position_rmse_m",      "op": "lt",  "value": 2.5,   "label": "Position RMSE <2.5m",      "weight": 100},
        ],
    },
    8: {
        "name": "Sensor Fusion – Fog Penetration",
        "criteria": [
            {"key": "collision",            "op": "eq",  "value": False,  "label": "No Collision in Fog",      "weight": 100},
        ],
    },
    9: {
        "name": "PAEB – Pedestrian AEB",
        "criteria": [
            {"key": "pedestrian_hit",       "op": "eq",  "value": False,  "label": "No Pedestrian Hit",        "weight": 100},
        ],
    },
    10: {
        "name": "Local Grid Map – Occupancy Grid",
        "criteria": [
            {"key": "processing_fps",       "op": "gt",  "value": 15.0,  "label": "Processing FPS >15",       "weight": 100},
        ],
    },
    11: {
        "name": "Evasive Steering – Obstacle Avoidance",
        "criteria": [
            {"key": "lane_departure_duration_s", "op": "lt", "value": 3.0, "label": "Lane dep. dur <3s",       "weight": 100},
        ],
    },
    12: {
        "name": "Unprotected Left Turn – Gap Acceptance",
        "criteria": [
            {"key": "wait_time_before_turn_s", "op": "gt", "value": 2.0, "label": "Wait time >2.0s",           "weight": 100},
        ],
    },
    13: {
        "name": "Overtaking – Safe Lane Change",
        "criteria": [
            {"key": "time_in_opposite_lane_s", "op": "lt", "value": 8.0, "label": "Opp. lane time <8s",        "weight": 100},
        ],
    },
    14: {
        "name": "CACC – Cooperative Adaptive Cruise (V2V)",
        "criteria": [
            {"key": "string_instability_variance", "op": "lt", "value": 0.5, "label": "String var <0.5",        "weight": 100},
        ],
    },
    15: {
        "name": "Imitation Learning – Behavioural Cloning",
        "criteria": [
            {"key": "manual_takeovers",     "op": "eq",  "value": 0,     "label": "Zero Manual Takeovers",     "weight": 100},
        ],
    },
    16: {
        "name": "Construction Zone – Cone Navigation",
        "criteria": [
            {"key": "cones_hit",            "op": "eq",  "value": 0,     "label": "Zero Cones Hit",            "weight": 100},
        ],
    },
    17: {
        "name": "Pedestrian Intent Prediction",
        "criteria": [
            {"key": "reaction_time_s",      "op": "lt",  "value": 0.8,   "label": "Reaction time <0.8s",       "weight": 100},
        ],
    },
    18: {
        "name": "Highway Merging – Speed Matching",
        "criteria": [
            {"key": "merge_speed_delta_kmh", "op": "lt", "value": 10.0,  "label": "Speed delta <10 km/h",      "weight": 100},
        ],
    },
    19: {
        "name": "Emergency Yield – Emergency Vehicle",
        "criteria": [
            {"key": "time_to_pull_over_s",  "op": "lt",  "value": 5.0,   "label": "Pull over time <5s",        "weight": 100},
        ],
    },
    20: {
        "name": "Sensor Degradation – Fault Tolerance",
        "criteria": [
            {"key": "speed_during_fault_kmh", "op": "lte", "value": 20.0, "label": "Fault speed ≤20 km/h",     "weight": 100},
        ],
    },
    21: {
        "name": "AVP – Automated Valet Parking",
        "criteria": [
            {"key": "total_time_s",         "op": "lt",  "value": 60.0,  "label": "Total time <60s",           "weight": 50},
            {"key": "collisions",           "op": "eq",  "value": 0,     "label": "Zero Collisions",           "weight": 50},
        ],
    },
    22: {
        "name": "LDW – Lane Departure Warning",
        "criteria": [
            {"key": "lane_invasions_count", "op": "eq",  "value": 0,     "label": "Zero Lane Invasions",       "weight": 100},
        ],
    },
    23: {
        "name": "EDR – Event Data Recorder (Blackbox)",
        "criteria": [
            {"key": "max_g_force_logged_g", "op": "gt",  "value": 0,     "label": "G-force logged >0",         "weight": 100},
        ],
    },
    24: {
        "name": "Monocular Depth AEB",
        "criteria": [
            {"key": "collision",            "op": "eq",  "value": False,  "label": "No Collision",              "weight": 50},
            {"key": "depth_estimation_error_pct", "op": "lt", "value": 10.0, "label": "Depth err <10%",         "weight": 50},
        ],
    },
    25: {
        "name": "Drivable Free-Space Detection",
        "criteria": [
            {"key": "off_road_duration_s",  "op": "lte", "value": 0.0,   "label": "Off-road dur = 0s",         "weight": 100},
        ],
    },
    26: {
        "name": "FCW – Cross Traffic Alert (DVS)",
        "criteria": [
            {"key": "reaction_time_s",      "op": "lt",  "value": 0.5,   "label": "Reaction time <0.5s",       "weight": 100},
        ],
    },
    27: {
        "name": "Optical Flow TTC",
        "criteria": [
            {"key": "ttc_calculation_error_s", "op": "lt", "value": 0.2, "label": "TTC error <0.2s",           "weight": 100},
        ],
    },
    28: {
        "name": "3D Point Cloud Clustering",
        "criteria": [
            {"key": "bounding_box_accuracy_pct", "op": "gt", "value": 80.0, "label": "BBox acc >80%",          "weight": 100},
        ],
    },
    29: {
        "name": "Semantic LiDAR – Obstacle Filtering",
        "criteria": [
            {"key": "false_positives_from_vegetation", "op": "eq", "value": 0, "label": "Zero Vegetation FP",  "weight": 100},
        ],
    },
    30: {
        "name": "Radar Doppler – Blind Spot Velocity",
        "criteria": [
            {"key": "relative_velocity_error_pct", "op": "lt", "value": 5.0, "label": "Velocity err <5%",      "weight": 100},
        ],
    },
}


# =============================================================================
# TERMINAL COLOURS  (ANSI)
# =============================================================================

class Clr:
    RESET  = "\033[0m"
    BOLD   = "\033[1m"
    RED    = "\033[91m"
    GREEN  = "\033[92m"
    YELLOW = "\033[93m"
    CYAN   = "\033[96m"
    GREY   = "\033[90m"
    WHITE  = "\033[97m"

def cprint(text, colour=Clr.WHITE, bold=False):
    prefix = Clr.BOLD if bold else ""
    print(f"{prefix}{colour}{text}{Clr.RESET}")


# =============================================================================
# SECURE DECRYPTOR
# =============================================================================

class SecureDecryptor:
    """
    Decrypts .dat files produced by SecureLogger in adas_student_lab.py.
    Supports both Fernet (primary) and zlib+base64 (fallback) encoding.
    """

    def __init__(self, key: bytes = _FERNET_KEY):
        if CRYPTO_AVAILABLE:
            self._fernet = Fernet(key)
        else:
            self._fernet = None

    def decrypt_file(self, filepath: str) -> dict | None:
        """
        Decrypt a single .dat log file.

        Returns:
            dict with the payload, or None if decryption fails.
        """
        try:
            with open(filepath, 'rb') as f:
                blob = f.read()

            if self._fernet:
                raw = self._fernet.decrypt(blob)
            else:
                raw = zlib.decompress(base64.b85decode(blob))

            return json.loads(raw.decode('utf-8'))

        except (InvalidToken if CRYPTO_AVAILABLE else Exception) as e:
            cprint(f"  [!] Invalid token in {filepath}: {e}", Clr.RED)
            return None
        except Exception as e:
            cprint(f"  [!] Failed to decrypt {filepath}: {e}", Clr.RED)
            return None


# =============================================================================
# EVALUATOR
# =============================================================================

class Evaluator:
    """
    Evaluates a decrypted payload against the GRADE_CRITERIA table.
    Returns a structured result dict.
    """

    OPERATORS = {
        'eq':  lambda a, b: a == b,
        'neq': lambda a, b: a != b,
        'lt':  lambda a, b: a <  b,
        'lte': lambda a, b: a <= b,
        'gt':  lambda a, b: a >  b,
        'gte': lambda a, b: a >= b,
    }

    def evaluate(self, payload: dict) -> dict:
        """
        Evaluate a single student log payload.

        Returns:
            result dict with keys:
              student_id, exp_id, exp_name, timestamp,
              criteria_results, total_score, grade, pass_fail
        """
        exp_id     = payload.get("exp_id", -1)
        student_id = payload.get("student_id", "UNKNOWN")
        timestamp  = payload.get("timestamp", "N/A")
        telemetry  = payload.get("telemetry", {})

        if exp_id not in GRADE_CRITERIA:
            return {
                "student_id":      student_id,
                "exp_id":          exp_id,
                "exp_name":        "Unknown",
                "timestamp":       timestamp,
                "criteria_results": [],
                "total_score":     0,
                "grade":           "N/A",
                "pass_fail":       "FAIL",
                "error":           f"Exp {exp_id} not in grading table",
            }

        spec = GRADE_CRITERIA[exp_id]
        crit_results = []
        total_score  = 0.0

        for criterion in spec["criteria"]:
            key     = criterion["key"]
            op      = criterion["op"]
            target  = criterion["value"]
            label   = criterion["label"]
            weight  = criterion["weight"]
            measured = telemetry.get(key, None)

            passed  = False
            comment = ""

            if measured is None:
                comment = "Missing telemetry key"
            else:
                try:
                    op_fn  = self.OPERATORS[op]
                    passed = op_fn(measured, target)
                    comment = (f"{measured} {self._op_symbol(op)} {target} "
                               f"→ {'✓ PASS' if passed else '✗ FAIL'}")
                except Exception as e:
                    comment = f"Eval error: {e}"

            earned  = weight if passed else 0
            total_score += earned

            crit_results.append({
                "label":    label,
                "key":      key,
                "op":       op,
                "target":   target,
                "measured": measured,
                "weight":   weight,
                "earned":   earned,
                "passed":   passed,
                "comment":  comment,
            })

        # Map score to grade
        grade     = self._score_to_grade(total_score)
        pass_fail = "PASS" if total_score >= 60 else "FAIL"

        return {
            "student_id":       student_id,
            "exp_id":           exp_id,
            "exp_name":         spec["name"],
            "timestamp":        timestamp,
            "criteria_results": crit_results,
            "total_score":      round(total_score, 1),
            "grade":            grade,
            "pass_fail":        pass_fail,
            "raw_telemetry":    telemetry,
        }

    @staticmethod
    def _op_symbol(op: str) -> str:
        return {"eq": "==", "neq": "!=", "lt": "<",
                "lte": "≤", "gt": ">", "gte": "≥"}.get(op, op)

    @staticmethod
    def _score_to_grade(score: float) -> str:
        if   score >= 90: return "A+"
        elif score >= 85: return "A"
        elif score >= 80: return "A-"
        elif score >= 75: return "B+"
        elif score >= 70: return "B"
        elif score >= 65: return "B-"
        elif score >= 60: return "C+"
        elif score >= 55: return "C"
        elif score >= 50: return "C-"
        elif score >= 40: return "D"
        else:             return "F"


# =============================================================================
# REPORT WRITER
# =============================================================================

class ReportWriter:
    """
    Writes the grading results to a CSV file and prints a summary table.
    """

    REPORT_COLUMNS = [
        "File",
        "Student ID",
        "Exp ID",
        "Experiment Name",
        "Timestamp",
        "Score / 100",
        "Grade",
        "Pass/Fail",
        "Criterion 1",
        "C1 Measured",
        "C1 Result",
        "Criterion 2",
        "C2 Measured",
        "C2 Result",
    ]

    def write_csv(self, results: list[dict], output_path: str):
        """
        Write detailed results to a CSV file.
        Each row = one student's submission for one experiment.
        """
        rows = []
        for r in results:
            crits = r["criteria_results"]
            row = {
                "File":              r.get("source_file", ""),
                "Student ID":        r["student_id"],
                "Exp ID":            r["exp_id"],
                "Experiment Name":   r["exp_name"],
                "Timestamp":         r["timestamp"],
                "Score / 100":       r["total_score"],
                "Grade":             r["grade"],
                "Pass/Fail":         r["pass_fail"],
                "Criterion 1":       crits[0]["label"]    if len(crits) > 0 else "",
                "C1 Measured":       crits[0]["measured"]  if len(crits) > 0 else "",
                "C1 Result":         "PASS" if (len(crits) > 0 and crits[0]["passed"]) else "FAIL",
                "Criterion 2":       crits[1]["label"]    if len(crits) > 1 else "",
                "C2 Measured":       crits[1]["measured"]  if len(crits) > 1 else "",
                "C2 Result":         "PASS" if (len(crits) > 1 and crits[1]["passed"]) else ("FAIL" if len(crits) > 1 else ""),
            }
            rows.append(row)

        with open(output_path, 'w', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=self.REPORT_COLUMNS)
            writer.writeheader()
            writer.writerows(rows)

        cprint(f"\n✓ CSV report written → {output_path}", Clr.GREEN, bold=True)

    def print_summary(self, results: list[dict]):
        """Print a colour-coded summary to the terminal."""
        if not results:
            cprint("No results to display.", Clr.YELLOW)
            return

        cprint("\n" + "═" * 90, Clr.CYAN)
        cprint("  ADAS ULTIMATE LAB – GRADING REPORT", Clr.CYAN, bold=True)
        cprint("═" * 90, Clr.CYAN)

        table_data = []
        for r in results:
            pf_colour = Clr.GREEN if r["pass_fail"] == "PASS" else Clr.RED
            score_str = f"{r['total_score']:5.1f}"
            table_data.append([
                r.get("source_file", "")[:20],
                r["student_id"][:15],
                r["exp_id"],
                r["exp_name"][:35],
                score_str,
                r["grade"],
                f"{pf_colour}{r['pass_fail']}{Clr.RESET}",
            ])

        headers = ["File", "Student", "Exp", "Experiment Name", "Score", "Grade", "P/F"]

        if TABULATE_AVAILABLE:
            print(tabulate(table_data, headers=headers, tablefmt="rounded_outline"))
        else:
            # Fallback plain table
            header_line = "  ".join(f"{h:<20}" for h in headers)
            cprint(header_line, Clr.YELLOW)
            cprint("-" * 90, Clr.GREY)
            for row in table_data:
                print("  ".join(f"{str(c):<20}" for c in row))

        # Statistics
        scores = [r["total_score"] for r in results]
        cprint("\n" + "─" * 90, Clr.GREY)
        cprint(f"  Total submissions : {len(results)}", Clr.WHITE)
        cprint(f"  Pass rate         : {sum(1 for r in results if r['pass_fail']=='PASS')}/{len(results)}", Clr.WHITE)
        cprint(f"  Mean score        : {sum(scores)/len(scores):.1f} / 100", Clr.WHITE)
        cprint(f"  Highest score     : {max(scores):.1f}", Clr.GREEN)
        cprint(f"  Lowest score      : {min(scores):.1f}", Clr.RED)
        cprint("═" * 90 + "\n", Clr.CYAN)

        # Per-student drill-down
        self._print_drill_down(results)

    def _print_drill_down(self, results: list[dict]):
        """Print criterion-level detail for each submission."""
        cprint("  CRITERION-LEVEL DETAIL", Clr.CYAN, bold=True)
        cprint("─" * 90, Clr.GREY)

        for r in results:
            score_col = Clr.GREEN if r["pass_fail"] == "PASS" else Clr.RED
            cprint(f"\n  [{r['student_id']}] Exp {r['exp_id']}: {r['exp_name']} "
                   f"→ {r['total_score']}/100 ({r['grade']}) "
                   f"[{r['pass_fail']}]", score_col, bold=True)

            for crit in r["criteria_results"]:
                icon  = "  ✓" if crit["passed"] else "  ✗"
                col   = Clr.GREEN if crit["passed"] else Clr.RED
                line  = (f"{icon} {crit['label']:<40} "
                         f"Measured: {str(crit['measured']):<12}  "
                         f"{crit['comment']}")
                cprint(line, col)


# =============================================================================
# MAIN GRADER ORCHESTRATOR
# =============================================================================

class TeacherGrader:
    """
    Top-level controller: scans a folder, decrypts, evaluates, and reports.
    """

    def __init__(self, key: bytes = _FERNET_KEY):
        self.decryptor = SecureDecryptor(key)
        self.evaluator = Evaluator()
        self.reporter  = ReportWriter()

    def grade_folder(self, folder: str, output_csv: str):
        folder_path = Path(folder)
        if not folder_path.exists():
            cprint(f"[Error] Folder not found: {folder}", Clr.RED, bold=True)
            sys.exit(1)

        dat_files = sorted(folder_path.glob("*.dat"))
        if not dat_files:
            cprint(f"[Warn] No .dat files found in: {folder}", Clr.YELLOW)
            sys.exit(0)

        cprint(f"\n[Grader] Found {len(dat_files)} submission(s) in: {folder}\n",
               Clr.CYAN, bold=True)

        results = []
        for fp in dat_files:
            cprint(f"  Decrypting: {fp.name}", Clr.GREY)
            payload = self.decryptor.decrypt_file(str(fp))
            if payload is None:
                cprint(f"  [SKIP] Could not decrypt {fp.name}", Clr.YELLOW)
                continue

            result = self.evaluator.evaluate(payload)
            result["source_file"] = fp.name
            results.append(result)

        if not results:
            cprint("[Grader] No valid submissions could be graded.", Clr.RED)
            sys.exit(1)

        # Output
        self.reporter.print_summary(results)
        self.reporter.write_csv(results, output_csv)

    def grade_single(self, filepath: str, output_csv: str):
        """Grade a single .dat file."""
        cprint(f"\n[Grader] Grading single file: {filepath}\n", Clr.CYAN, bold=True)
        payload = self.decryptor.decrypt_file(filepath)
        if payload is None:
            cprint("[Error] Decryption failed.", Clr.RED, bold=True)
            sys.exit(1)
        result = self.evaluator.evaluate(payload)
        result["source_file"] = Path(filepath).name
        self.reporter.print_summary([result])
        self.reporter.write_csv([result], output_csv)

    def interactive_mode(self):
        """
        Interactive CLI for the teacher when no arguments are supplied.
        Prompts for folder or file, then runs grading.
        """
        cprint("═" * 60, Clr.CYAN)
        cprint("  ADAS ULTIMATE LAB – Teacher Grader", Clr.CYAN, bold=True)
        cprint("═" * 60, Clr.CYAN)
        cprint("  (1) Grade a folder of .dat files", Clr.WHITE)
        cprint("  (2) Grade a single .dat file", Clr.WHITE)
        cprint("  (3) Exit", Clr.WHITE)
        choice = input("\n  Select option [1/2/3]: ").strip()

        if choice == "1":
            folder = input("  Enter folder path: ").strip()
            output = input("  Output CSV path [grading_report.csv]: ").strip()
            output = output or "grading_report.csv"
            self.grade_folder(folder, output)

        elif choice == "2":
            filepath = input("  Enter .dat file path: ").strip()
            output   = input("  Output CSV path [grading_report.csv]: ").strip()
            output   = output or "grading_report.csv"
            self.grade_single(filepath, output)

        elif choice == "3":
            cprint("Goodbye.", Clr.GREY)
        else:
            cprint("Invalid choice.", Clr.RED)


# =============================================================================
# UTILITY: DECRYPT & INSPECT (for teacher debugging)
# =============================================================================

def inspect_dat_file(filepath: str):
    """
    Standalone utility: decrypt a .dat file and pretty-print its contents.
    Useful for manual inspection without running the full grader.
    """
    d = SecureDecryptor()
    payload = d.decrypt_file(filepath)
    if payload is None:
        print("[inspect] Failed to decrypt.")
        return
    cprint(f"\n{'─'*60}", Clr.CYAN)
    cprint(f"  INSPECTING: {filepath}", Clr.CYAN, bold=True)
    cprint(f"{'─'*60}", Clr.CYAN)
    print(json.dumps(payload, indent=2, default=str))
    cprint(f"{'─'*60}\n", Clr.CYAN)


# =============================================================================
# CLI ENTRY POINT
# =============================================================================

def parse_args():
    parser = argparse.ArgumentParser(
        description="ADAS Ultimate Lab – Teacher Grader",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Grade all .dat files in a folder:
  python teacher_grader.py --folder ./submissions --output results.csv

  # Grade a single file:
  python teacher_grader.py --file student_S001_exp1_20260610.dat

  # Inspect (decrypt & pretty-print) without grading:
  python teacher_grader.py --inspect student_S001_exp1_20260610.dat

  # Interactive mode (no arguments needed):
  python teacher_grader.py
        """
    )

    parser.add_argument('--folder',  type=str, default=None,
                        help="Path to folder containing .dat student logs.")
    parser.add_argument('--file',    type=str, default=None,
                        help="Path to a single .dat file to grade.")
    parser.add_argument('--inspect', type=str, default=None,
                        help="Decrypt and pretty-print a .dat file.")
    parser.add_argument('--output',  type=str, default="grading_report.csv",
                        help="Output CSV file path (default: grading_report.csv).")
    parser.add_argument('--key',     type=str, default=None,
                        help="Override Fernet encryption key (base64 encoded).")

    return parser.parse_args()


def main():
    args   = parse_args()
    key    = args.key.encode() if args.key else _FERNET_KEY
    grader = TeacherGrader(key=key)

    if args.inspect:
        inspect_dat_file(args.inspect)

    elif args.folder:
        grader.grade_folder(args.folder, args.output)

    elif args.file:
        grader.grade_single(args.file, args.output)

    else:
        grader.interactive_mode()


if __name__ == '__main__':
    main()
