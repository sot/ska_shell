# Licensed under a 3-clause BSD style license - see LICENSE.rst
import os
import threading
import time

import pytest
from six.moves import cStringIO as StringIO

from ska_shell import (
    NonZeroReturnCode,
    RunTimeoutError,
    ShellError,
    Spawn,
    bash,
    bash_shell,
    getenv,
    importenv,
    run_shell,
    tcsh,
    tcsh_shell,
)

HAS_HEAD_CIAO = os.path.exists("/soft/ciao/bin/ciao.sh")
HAS_HEAD_ASCDS = os.path.exists("/home/ascds/.ascrc")

outfile = "ska_shell_test.dat"

# Skip the entire test suite on Windows
pytestmark = pytest.mark.skipif(
    os.name == "nt", reason="ska_shell not supported on Windows"
)


class TestSpawn:
    def setup_method(self):
        self.f = StringIO()
        self.g = StringIO()

    def test_ok(self):
        spawn = Spawn(stdout=self.f)
        spawn.run(["echo", "hello world"])
        assert spawn.exitstatus == 0
        assert spawn.outlines == ["hello world\n"]
        assert self.f.getvalue() == "hello world\n"

    def test_os_error(self):
        spawn = Spawn(stdout=None)
        with pytest.raises(OSError):
            spawn.run("bad command")
        assert spawn.exitstatus is None

    def test_timeout_error(self):
        spawn = Spawn(shell=True, timeout=1, stdout=None)
        with pytest.raises(RunTimeoutError):
            spawn.run("sleep 5")
        assert spawn.exitstatus is None

    def test_grab_stderr(self, tmpdir):
        tmp = tmpdir.join("test.out")
        spawn = Spawn(stderr=tmp.open("w"), stdout=None)
        spawn.run('perl -e "print STDERR 123456"', shell=True)

        assert tmp.read() == "123456"
        assert spawn.exitstatus == 0

    def test_multi_stdout(self):
        spawn = Spawn(stdout=[self.f, self.g])
        spawn.run('perl -e "print 123456"', shell=True)
        assert self.f.getvalue() == "123456"
        assert self.g.getvalue() == "123456"
        assert spawn.exitstatus == 0

    def test_shell_error(self):
        # With shell=True you don't get an OSError
        spawn = Spawn(shell=True, stdout=None)
        spawn.run("sadfasdfasdf")
        assert spawn.exitstatus != 0
        assert spawn.exitstatus is not None


class TestBash:
    def test_bash(self):
        outlines = bash("echo line1; echo line2")
        assert outlines == ["line1", "line2"]

    def test_bash_shell(self):
        outlines, env = bash_shell("echo line1; echo line2")
        assert outlines == ["line1", "line2"]
        assert env == {}

    def test_env(self):
        envs = getenv('export TEST_ENV_VARA="hello"')
        assert envs["TEST_ENV_VARA"] == "hello"
        assert "TEST_ENV_VARA" not in os.environ

        outlines = bash("echo $TEST_ENV_VARA", env=envs)
        assert outlines == ["hello"]

        envs = getenv("echo", env={"TEST_ENV_VARA": "one"}, shell="bash")
        assert envs["TEST_ENV_VARA"] == "one"
        assert "TEST_ENV_VARA" not in os.environ

        envs = getenv(
            "echo", env={"TEST_ENV_VARA": "two"}, shell="bash", importenv=True
        )
        assert envs["TEST_ENV_VARA"] == "two"
        assert os.environ["TEST_ENV_VARA"] == "two"

        envs = getenv('export TEST_ENV_VARA="hello"', shell="bash", importenv=True)
        assert envs["TEST_ENV_VARA"] == "hello"
        assert os.environ["TEST_ENV_VARA"] == "hello"

    def test_promptenv(self):
        # Confirm that a messed up PS1 won't be a problem
        # If the user messes with the prompts during use of the shell, all bets are off
        # This test will just hang if the fix isn't implemented (should add pytest-timeout)
        outlines = bash("echo 'hello'", env={"PS1": "(hello) \\s-\\v\\$"})
        assert outlines == ["hello"]

    def test_importenv(self):
        importenv('export TEST_ENV_VARC="hello"', env={"TEST_ENV_VARB": "world"})
        assert os.environ["TEST_ENV_VARC"] == "hello"
        assert os.environ["TEST_ENV_VARB"] == "world"

    def test_logfile(self):
        logfile = StringIO()
        cmd = "echo line1; echo line2"
        bash(cmd, logfile=logfile)
        outlines = logfile.getvalue().splitlines()

        # Note that starting bash may generate cruft at the beginning (e.g. the
        # annoying message on catalina that zsh is now the default shell). So
        # the tests reference expected output from the end of the log not the
        # beginning.
        assert outlines[-4].endswith(cmd)
        assert outlines[-3] == "line1"
        assert outlines[-2] == "line2"
        assert outlines[-1].startswith("Bash")

    @pytest.mark.skipif(
        "not HAS_HEAD_CIAO", reason="Test requires /soft/ciao/bin/ciao.sh"
    )
    def test_ciao(self):
        envs = getenv(". /soft/ciao/bin/ciao.sh")
        test_script = ["printenv {}".format(name) for name in sorted(envs)]
        outlines = bash("\n".join(test_script), env=envs)
        assert outlines == [envs[name] for name in sorted(envs)]

    def test_check(self):
        out = bash("lsd; echo DONE", check=False)
        assert len(out) == 2
        assert out[-1] == "DONE"

        with pytest.raises(NonZeroReturnCode):
            out = bash("lsd; echo DONE", check=True)


class TestTcsh:
    def test_tcsh(self):
        outlines = tcsh("echo line1; echo line2")
        assert outlines == ["line1", "line2"]

    def test_tcsh_shell(self):
        outlines, env = tcsh_shell("echo line1; echo line2")
        assert outlines == ["line1", "line2"]
        assert env == {}

    def test_env(self):
        envs = getenv('setenv TEST_ENV_VAR2 "hello"', shell="tcsh")
        assert envs["TEST_ENV_VAR2"] == "hello"
        assert "TEST_ENV_VAR2" not in os.environ

        outlines = tcsh("echo $TEST_ENV_VAR2", env=envs)
        assert outlines == ["hello"]

        envs = getenv("echo", env={"TEST_ENV_VAR2": "one"}, shell="tcsh")
        assert envs["TEST_ENV_VAR2"] == "one"
        assert "TEST_ENV_VAR2" not in os.environ

        envs = getenv(
            "echo", env={"TEST_ENV_VAR2": "two"}, shell="tcsh", importenv=True
        )
        assert envs["TEST_ENV_VAR2"] == "two"
        assert os.environ["TEST_ENV_VAR2"] == "two"

        envs = getenv('setenv TEST_ENV_VAR2 "hello"', shell="tcsh", importenv=True)
        assert envs["TEST_ENV_VAR2"] == "hello"
        assert os.environ["TEST_ENV_VAR2"] == "hello"

    def test_importenv(self):
        importenv(
            'setenv TEST_ENV_VAR3 "hello"', env={"TEST_ENV_VAR4": "world"}, shell="tcsh"
        )
        assert os.environ["TEST_ENV_VAR3"] == "hello"
        assert os.environ["TEST_ENV_VAR4"] == "world"

    def test_logfile(self, tmpdir):
        logfile = StringIO()
        cmd = "echo line1; echo line2"
        tcsh(cmd, logfile=logfile)
        out = logfile.getvalue()
        outlines = out.strip().splitlines()
        assert outlines[0].endswith(cmd)
        # assert outlines[1] == ''
        assert outlines[1] == "line1"
        assert outlines[2] == "line2"
        assert outlines[3].startswith("Tcsh")

    @pytest.mark.skipif("not HAS_HEAD_ASCDS", reason="Test requires /home/ascds/.ascrc")
    def test_ascds(self):
        envs = getenv("source /home/ascds/.ascrc -r release", shell="tcsh")
        test_script = ["printenv {}".format(name) for name in sorted(envs)]
        outlines = tcsh("\n".join(test_script), env=envs)
        assert outlines == [envs[name] for name in sorted(envs)]

    @pytest.mark.skipif(
        "not HAS_HEAD_CIAO", reason="Test requires /soft/ciao/bin/ciao.sh"
    )
    def test_ciao(self):
        envs = getenv("source /soft/ciao/bin/ciao.csh", shell="tcsh")
        test_script = ["printenv {}".format(name) for name in sorted(envs)]
        outlines = tcsh("\n".join(test_script), env=envs)
        assert outlines == [envs[name] for name in sorted(envs)]

    def test_check(self):
        out = bash("lsd; echo DONE", check=False)
        assert len(out) == 2
        assert out[-1] == "DONE"

        with pytest.raises(NonZeroReturnCode):
            out = bash("lsd; echo DONE", check=True)


@pytest.mark.parametrize("shell_fn", [bash, tcsh])
@pytest.mark.parametrize("unbuffered", [False, True])
def test_inherit_env(shell_fn, unbuffered, monkeypatch):
    monkeypatch.setenv("SKA_TEST_PARENT", "parent")
    env = {"SKA_TEST_CHILD": "child"}
    cmd = 'printenv | grep -E "^SKA_TEST_(PARENT|CHILD)=" | sort'
    assert shell_fn(cmd, env=env) == [
        "SKA_TEST_CHILD=child",
        "SKA_TEST_PARENT=parent",
    ]
    assert shell_fn(cmd, env=env, inherit_env=False, unbuffered=unbuffered) == [
        "SKA_TEST_CHILD=child"
    ]
    assert env == {"SKA_TEST_CHILD": "child"}
    assert os.environ["SKA_TEST_PARENT"] == "parent"


@pytest.mark.parametrize(
    "shell_fn, cmd",
    [(bash_shell, 'echo "${SKA_TEST_PARENT-0}"'), (tcsh_shell, "echo $?SKA_TEST_PARENT")],
)
def test_clean_shell(shell_fn, cmd, monkeypatch):
    monkeypatch.setenv("SKA_TEST_PARENT", "parent")
    lines, _ = shell_fn(cmd, inherit_env=False)
    assert lines == ["0"]


@pytest.mark.parametrize("get_env", [getenv, importenv])
def test_clean_getenv(get_env, monkeypatch):
    monkeypatch.setattr(os, "environ", os.environ.copy())
    os.environ["SKA_TEST_PARENT"] = "parent"
    os.environ.pop("SKA_TEST_RESULT", None)
    changes = get_env(
        'export SKA_TEST_RESULT="${SKA_TEST_PARENT-absent}"', inherit_env=False
    )
    assert changes["SKA_TEST_RESULT"] == "absent"
    assert os.environ["SKA_TEST_PARENT"] == "parent"
    if get_env is importenv:
        assert os.environ["SKA_TEST_RESULT"] == "absent"
    else:
        assert "SKA_TEST_RESULT" not in os.environ


@pytest.mark.parametrize("shell_fn", [bash_shell, tcsh_shell])
def test_unbuffered_streaming(shell_fn, tmpdir):
    """With unbuffered=True, output must appear in the logfile as lines are
    produced, not all at once when the process exits."""
    logpath = tmpdir.join("stream.log")
    snapshot = {}

    def peek():
        time.sleep(0.4)
        snapshot["content"] = logpath.read() if logpath.exists() else ""

    # Use sentinels that don't appear in the echoed command header.
    cmd = "echo __alpha__\nsleep 1\necho __beta__"
    t = threading.Thread(target=peek)
    with open(str(logpath), "w", buffering=1) as fh:
        t.start()
        shell_fn(cmd, unbuffered=True, logfile=fh)
    t.join()

    mid_lines = snapshot["content"].splitlines()
    assert "__alpha__" in mid_lines, f"'__alpha__' line should be present at 0.4s, got: {mid_lines!r}"
    assert "__beta__" not in mid_lines, f"'__beta__' line should not be present at 0.4s, got: {mid_lines!r}"

    full_lines = logpath.read().splitlines()
    assert "__alpha__" in full_lines
    assert "__beta__" in full_lines


@pytest.mark.parametrize("shell", ["bash", "tcsh"])
def test_unbuffered_getenv(shell):
    """unbuffered=True must not break __PRINTENV__ parsing for getenv/importenv."""
    setter = 'export UNBUF_VAR="value"' if shell == "bash" else 'setenv UNBUF_VAR "value"'
    _, env = run_shell(setter, shell=shell, unbuffered=True, getenv=True)
    assert env.get("UNBUF_VAR") == "value"


@pytest.mark.parametrize("shell", ["bash", "tcsh"])
def test_unbuffered_lines_no_cr(shell):
    """pty OPOST is disabled, so lines must not carry stray '\\r' chars."""
    outlines, _ = run_shell("echo one\necho two", shell=shell, unbuffered=True)
    assert outlines == ["one", "two"]


@pytest.mark.parametrize("shell", ["bash", "tcsh"])
def test_err(shell):
    cmds = """
    echo one
    idonotexist
    echo two
    echo three
    """
    with pytest.raises(
        ShellError,
        match="idonotexist.*[Cc]ommand not found|[Cc]ommand not found.*idonotexist",
    ):
        run_shell(cmds, shell=shell)
