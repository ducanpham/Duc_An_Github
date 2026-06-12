"""
LaTeX-to-PyTorch Cost Function Parser
======================================
Converts LaTeX mathematical expressions into executable PyTorch loss functions.

Pipeline:
    LaTeX string → template matching → PyTorch callable
    LaTeX string → latex2sympy2 → SymPy expression → sympytorch → PyTorch callable

The standard loss function signature is:
    loss_fn(predictions: dict, targets: dict, state: dict, params: dict) → Tensor

Supported templates:
    - 'mse'           : Mean Squared Error on state + control predictions
    - 'inconsistency' : Full physics-informed inconsistency cost
    - 'rmse'          : Root Mean Square Error
    - 'false_cue'     : False cue error with perception threshold
"""

import re
import logging
from typing import Callable, Optional

import torch
import torch.nn.functional as F

from src.utils import LATEX_SYMBOL_TABLE, build_double_integrator

logger = logging.getLogger(__name__)


# =============================================================================
# LATEX COST PARSER
# =============================================================================
class LatexCostParser:
    """
    Parse LaTeX cost-function strings into executable PyTorch callables.

    The parser uses a two-stage pipeline:
        1. **Template matching** – fast, reliable path for known cost patterns.
        2. **Symbolic parsing** – fallback via ``latex2sympy2`` + ``sympytorch``
           for arbitrary LaTeX expressions.

    Parameters
    ----------
    symbol_table : dict, optional
        LaTeX-symbol → code-variable mapping.  Falls back to
        ``LATEX_SYMBOL_TABLE`` from :mod:`src.utils`.

    Examples
    --------
    >>> parser = LatexCostParser()
    >>> loss_fn = parser.parse(r"\\sum (x_{t+1} - \\hat{x}_{t+1})^2")
    >>> loss = loss_fn(predictions, targets, state, params)
    """

    # Pre-compiled regex patterns for LaTeX constructs
    _PATTERNS = {
        "sum": re.compile(r"\\sum|\\Sigma|∑", re.IGNORECASE),
        "hat": re.compile(r"\\hat\{[^}]+\}|\\widehat\{[^}]+\}"),
        "x_next": re.compile(r"x_\{?\s*t\s*\+\s*1"),
        "u_control": re.compile(r"u_\{?\s*t"),
        "rmse_sqrt": re.compile(r"\\sqrt|RMSE|rmse", re.IGNORECASE),
        "frac": re.compile(r"\\frac"),
        "max_op": re.compile(r"\\max|\\operatorname\{max\}", re.IGNORECASE),
        "threshold": re.compile(r"threshold|thresh|\\epsilon", re.IGNORECASE),
        "mse_pattern": re.compile(
            r"\(.*-.*\)\s*\^\s*2|\\left\(.*-.*\\right\)\s*\^\s*2"
        ),
        "alpha": re.compile(r"\\alpha|α"),
    }

    def __init__(self, symbol_table: Optional[dict] = None):
        self.symbol_table = symbol_table if symbol_table is not None else LATEX_SYMBOL_TABLE
        # Build reverse mapping: code_var → latex symbol
        self._code_to_latex = {
            v["code_var"]: k for k, v in self.symbol_table.items()
        }
        logger.debug(
            "LatexCostParser initialised with %d symbols", len(self.symbol_table)
        )

    # --------------------------------------------------------------------- #
    # PUBLIC API
    # --------------------------------------------------------------------- #
    def parse(self, latex_str: str) -> Callable:
        """
        Parse a LaTeX string into a PyTorch loss function.

        Parameters
        ----------
        latex_str : str
            A LaTeX mathematical expression describing the cost function.

        Returns
        -------
        loss_fn : callable
            ``loss_fn(predictions, targets, state, params) → Tensor``

        Raises
        ------
        ValueError
            If neither template matching nor symbolic parsing succeeds.
        """
        latex_str = latex_str.strip()
        if not latex_str:
            raise ValueError("Empty LaTeX string provided.")

        # Stage 1: template matching (fast & reliable)
        template = self._match_template(latex_str)
        if template is not None:
            logger.info("LaTeX matched template '%s'", template)
            return self._build_loss_from_template(template)

        # Stage 2: symbolic parsing (arbitrary expressions)
        logger.info("No template match – attempting symbolic parse")
        return self._parse_symbolic(latex_str)

    # --------------------------------------------------------------------- #
    # TEMPLATE MATCHING
    # --------------------------------------------------------------------- #
    def _match_template(self, latex_str: str) -> Optional[str]:
        """
        Identify which known cost-function template a LaTeX string matches.

        Matching rules (checked in priority order):
            1. Contains ``sum``, ``x_{t+1``, ``hat``, *and* ``u_{t``
               → ``'inconsistency'``
            2. Contains ``RMSE`` or (``sqrt`` *and* ``frac``)
               → ``'rmse'``
            3. Contains ``max`` *and* ``threshold``
               → ``'false_cue'``
            4. Any simple MSE-like pattern ``(… - …)²``
               → ``'mse'``

        Parameters
        ----------
        latex_str : str
            Raw LaTeX string.

        Returns
        -------
        str or None
            Template name, or *None* if no template matches.
        """
        has_sum = bool(self._PATTERNS["sum"].search(latex_str))
        has_hat = bool(self._PATTERNS["hat"].search(latex_str))
        has_x_next = bool(self._PATTERNS["x_next"].search(latex_str))
        has_u = bool(self._PATTERNS["u_control"].search(latex_str))
        has_sqrt = bool(self._PATTERNS["rmse_sqrt"].search(latex_str))
        has_frac = bool(self._PATTERNS["frac"].search(latex_str))
        has_max = bool(self._PATTERNS["max_op"].search(latex_str))
        has_threshold = bool(self._PATTERNS["threshold"].search(latex_str))
        has_mse = bool(self._PATTERNS["mse_pattern"].search(latex_str))

        # Rule 1 – Inconsistency cost (most specific)
        if has_sum and has_x_next and has_hat and has_u:
            return "inconsistency"

        # Rule 2 – RMSE
        if has_sqrt and has_frac:
            return "rmse"
        # Also match explicit "RMSE" keyword even without \frac
        if bool(re.search(r"RMSE|rmse", latex_str)):
            return "rmse"

        # Rule 3 – False-cue
        if has_max and has_threshold:
            return "false_cue"

        # Rule 4 – Generic MSE
        if has_mse or (has_sum and has_hat):
            return "mse"

        return None

    # --------------------------------------------------------------------- #
    # SYMBOLIC PARSING (FALLBACK)
    # --------------------------------------------------------------------- #
    def _parse_symbolic(self, latex_str: str) -> Callable:
        """
        Parse an arbitrary LaTeX expression via ``latex2sympy2`` → ``sympytorch``.

        Parameters
        ----------
        latex_str : str
            LaTeX expression.

        Returns
        -------
        callable
            Standard loss-function signature.

        Raises
        ------
        ValueError
            If the symbolic pipeline cannot parse or convert the expression.
        """
        try:
            from latex2sympy2 import latex2sympy  # type: ignore
            import sympy as sp
        except ImportError:
            raise ValueError(
                "Symbolic LaTeX parsing requires the 'latex2sympy2' and "
                "'sympy' packages.  Install them with:\n"
                "  pip install latex2sympy2 sympy\n"
                "Alternatively, use a recognised template pattern."
            )

        # --- LaTeX → SymPy ---------------------------------------------------
        try:
            expr = latex2sympy(latex_str)
        except Exception as exc:
            raise ValueError(
                f"latex2sympy2 could not parse the expression:\n"
                f"  {latex_str}\n"
                f"Error: {exc}\n\n"
                f"Tip: ensure the LaTeX string uses standard notation "
                f"(\\sum, \\frac, ^{{2}}, etc.)."
            ) from exc

        # --- Identify free symbols and map to tensor keys --------------------
        free_syms = sorted(expr.free_symbols, key=lambda s: s.name)
        sym_name_map: dict[str, str] = {}
        for sym in free_syms:
            name = str(sym)
            # Try direct match to known code variables
            for latex_key, info in self.symbol_table.items():
                if name == info["code_var"] or name in latex_key:
                    sym_name_map[name] = info["code_var"]
                    break
            else:
                sym_name_map[name] = name  # keep as-is

        # --- SymPy → PyTorch via sympytorch ----------------------------------
        try:
            from sympytorch import SymPyModule  # type: ignore
        except ImportError:
            raise ValueError(
                "Symbolic conversion requires the 'sympytorch' package.\n"
                "  pip install sympytorch"
            )

        try:
            sympy_module = SymPyModule(expressions=[expr])
        except Exception as exc:
            raise ValueError(
                f"sympytorch could not convert the SymPy expression:\n"
                f"  {expr}\nError: {exc}"
            ) from exc

        # --- Wrap in standard signature --------------------------------------
        def _symbolic_loss(
            predictions: dict,
            targets: dict,
            state: dict,
            params: dict,
        ) -> torch.Tensor:
            # Collect all available tensor values from the dicts
            all_vars = {}
            for d in (predictions, targets, state, params):
                if d is not None:
                    all_vars.update(d)

            # Map symbol names to tensors
            kwargs = {}
            for sym in free_syms:
                name = str(sym)
                code_var = sym_name_map.get(name, name)
                if code_var in all_vars:
                    kwargs[name] = all_vars[code_var]
                else:
                    raise KeyError(
                        f"Symbol '{name}' (mapped to '{code_var}') not found "
                        f"in any of the input dicts."
                    )

            result = sympy_module(**kwargs)
            if isinstance(result, (list, tuple)):
                result = result[0]
            return result.mean()

        return _symbolic_loss

    # --------------------------------------------------------------------- #
    # TEMPLATE-BASED LOSS BUILDERS
    # --------------------------------------------------------------------- #
    def _build_loss_from_template(self, template_name: str, **kwargs) -> Callable:
        """
        Return the PyTorch loss callable for a recognised template.

        Parameters
        ----------
        template_name : str
            One of ``'mse'``, ``'inconsistency'``, ``'rmse'``, ``'false_cue'``.
        **kwargs
            Forwarded to the individual builder (currently unused).

        Returns
        -------
        callable
            ``loss_fn(predictions, targets, state, params) → Tensor``
        """
        builders = {
            "mse": self._build_mse,
            "inconsistency": self._build_inconsistency,
            "rmse": self._build_rmse,
            "false_cue": self._build_false_cue,
        }
        if template_name not in builders:
            raise ValueError(
                f"Unknown template '{template_name}'.  "
                f"Supported: {list(builders.keys())}"
            )
        return builders[template_name](**kwargs)

    # ---- individual builders ------------------------------------------------

    @staticmethod
    def _build_mse(**kwargs) -> Callable:
        """MSE on state predictions + control predictions."""

        def _mse_loss(
            predictions: dict,
            targets: dict,
            state: dict,
            params: dict,
        ) -> torch.Tensor:
            state_loss = F.mse_loss(
                predictions["x_S_next_pred"], targets["x_S_next"]
            )
            control_loss = F.mse_loss(
                predictions["u_S_pred"], targets["u_S_opt"]
            )
            return state_loss + control_loss

        return _mse_loss

    @staticmethod
    def _build_inconsistency(**kwargs) -> Callable:
        """Full inconsistency cost with physics-consistency penalty."""

        def _inconsistency_loss(
            predictions: dict,
            targets: dict,
            state: dict,
            params: dict,
        ) -> torch.Tensor:
            # Extract parameters
            alpha = params.get("alpha_weight", 1.0)
            dt = params.get("dt", 0.01)
            n_dof = params.get("n_dof", 3)

            # Convert scalar alpha to tensor if needed
            if not isinstance(alpha, torch.Tensor):
                alpha = torch.tensor(alpha, dtype=torch.float32)

            # Build physics matrices on the correct device
            device = predictions["x_S_next_pred"].device
            mat_A, mat_B = build_double_integrator(dt, n_dof)
            mat_A = mat_A.to(device)
            mat_B = mat_B.to(device)
            alpha = alpha.to(device)

            # Losses
            state_loss = F.mse_loss(
                predictions["x_S_next_pred"], targets["x_S_next"]
            )
            control_loss = F.mse_loss(
                predictions["u_S_pred"], targets["u_S_opt"]
            )

            # Physics consistency: x_physics = A @ x_S_t + B @ u_S_pred
            x_physics = (
                torch.einsum("ij,bj->bi", mat_A, state["x_S_t"])
                + torch.einsum("ij,bj->bi", mat_B, predictions["u_S_pred"])
            )
            consistency_loss = F.mse_loss(
                x_physics, predictions["x_S_next_pred"]
            )

            return state_loss + control_loss + alpha * consistency_loss

        return _inconsistency_loss

    @staticmethod
    def _build_rmse(**kwargs) -> Callable:
        """Root-mean-square error on state + control predictions."""

        def _rmse_loss(
            predictions: dict,
            targets: dict,
            state: dict,
            params: dict,
        ) -> torch.Tensor:
            state_mse = F.mse_loss(
                predictions["x_S_next_pred"], targets["x_S_next"]
            )
            control_mse = F.mse_loss(
                predictions["u_S_pred"], targets["u_S_opt"]
            )
            return torch.sqrt(state_mse) + torch.sqrt(control_mse)

        return _rmse_loss

    @staticmethod
    def _build_false_cue(**kwargs) -> Callable:
        """
        False-cue error with perception threshold.

        Penalises predictions that exceed a perception threshold while the
        corresponding target signal is below it (i.e. false motion cues).
        """

        def _false_cue_loss(
            predictions: dict,
            targets: dict,
            state: dict,
            params: dict,
        ) -> torch.Tensor:
            threshold = params.get("threshold", 0.17)
            if not isinstance(threshold, torch.Tensor):
                threshold = torch.tensor(
                    threshold,
                    dtype=predictions["x_S_next_pred"].dtype,
                    device=predictions["x_S_next_pred"].device,
                )

            # Error = predicted – target
            state_error = (
                predictions["x_S_next_pred"] - targets["x_S_next"]
            ).abs()

            # Only penalise where the error exceeds the threshold
            excess = torch.clamp(state_error - threshold, min=0.0)
            # max over components, then mean over batch
            false_cue = excess.max(dim=-1).values.mean()
            return false_cue

        return _false_cue_loss


# =============================================================================
# STANDALONE VALIDATION UTILITY
# =============================================================================
def validate_latex(latex_str: str) -> tuple[bool, str]:
    """
    Check whether a LaTeX string can be parsed into a loss function.

    Parameters
    ----------
    latex_str : str
        LaTeX mathematical expression.

    Returns
    -------
    success : bool
        ``True`` if parsing succeeds.
    message : str
        Human-readable status or error description.

    Examples
    --------
    >>> ok, msg = validate_latex(r"\\sum (x_{t+1} - \\hat{x}_{t+1})^2")
    >>> print(ok, msg)
    True  Matched template: inconsistency
    """
    parser = LatexCostParser()
    try:
        # Check template first
        template = parser._match_template(latex_str)
        if template is not None:
            return True, f"Matched template: {template}"

        # Attempt full parse (will try symbolic)
        parser.parse(latex_str)
        return True, "Parsed via symbolic pipeline (latex2sympy2 + sympytorch)"
    except ValueError as exc:
        return False, f"Parse failed: {exc}"
    except Exception as exc:
        return False, f"Unexpected error: {exc}"
