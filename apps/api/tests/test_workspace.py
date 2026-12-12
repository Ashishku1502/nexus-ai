from app.workspace import MAX_CONTEXT_CHARS, MAX_CONTEXT_FILES, select_context


def test_bm25_ranks_right_function_name_above_noisy_file(tmp_path):
    # Long noisy file with repeated generic task words ("user", "bug", "token")
    noise_lines = ["# user bug token check"] * 80 + [
        "def unrelated_helper():",
        "    # handles user token bug logging",
        "    return True",
    ]
    (tmp_path / "noise.py").write_text("\n".join(noise_lines) + "\n", encoding="utf-8")

    # Target file has few raw keyword matches, but the exact function name
    (tmp_path / "auth_tokens.py").write_text(
        "def helper_a():\n    return 1\n\n\n"
        "def rotate_refresh_token(user_id: str) -> str:\n"
        "    return f'tok-{user_id}'\n",
        encoding="utf-8",
    )

    ctx = select_context(tmp_path, "Fix rotate_refresh_token bug for user")
    assert set(ctx.keys()) == {"tree", "files"}
    assert list(ctx["files"].keys())[0] == "auth_tokens.py"
    rendered = ctx["files"]["auth_tokens.py"]
    assert "auth_tokens.py:" in rendered
    assert "rotate_refresh_token" in rendered


def test_chunking_python_and_non_python_with_line_numbers(tmp_path):
    (tmp_path / "mod.py").write_text(
        "class Alpha:\n"
        "    def a(self):\n"
        "        return 1\n\n\n"
        "def target_billing_calc(amount):\n"
        "    return amount * 2\n",
        encoding="utf-8",
    )
    ts_lines = [f"export const line_{i} = {i};" for i in range(1, 135)]
    ts_lines[70] = "export function calculateInvoiceTotal() { return 42; }"
    (tmp_path / "billing.ts").write_text("\n".join(ts_lines) + "\n", encoding="utf-8")

    ctx = select_context(tmp_path, "calculateInvoiceTotal and target_billing_calc")
    assert "mod.py" in ctx["files"]
    assert "billing.ts" in ctx["files"]
    # Non-Python file should include line numbers around the ~60-line chunk (lines 61-120)
    assert "billing.ts:61-120" in ctx["files"]["billing.ts"]
    assert "mod.py:" in ctx["files"]["mod.py"]


def test_select_context_keeps_secret_exclusion_and_limits(tmp_path):
    (tmp_path / ".env").write_text("SECRET=123\n", encoding="utf-8")
    (tmp_path / "credentials.py").write_text("API_KEY = 'secret'\n", encoding="utf-8")
    for i in range(MAX_CONTEXT_FILES + 4):
        (tmp_path / f"file_{i}.py").write_text(f"def fn_{i}():\n    return {i}\n", encoding="utf-8")
    big_body = "\n".join(f"def f_{i}():\n    return '{'x' * 300}'" for i in range(80))
    (tmp_path / "big.py").write_text(big_body, encoding="utf-8")

    ctx = select_context(tmp_path, "fn_1")
    assert ".env" not in ctx["tree"]
    assert "credentials.py" not in ctx["tree"]
    assert len(ctx["files"]) <= MAX_CONTEXT_FILES
    for content in ctx["files"].values():
        assert len(content) <= MAX_CONTEXT_CHARS
