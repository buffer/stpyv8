import logging
import re
import shutil
import subprocess
import sys

from setuptools import Extension, setup
from setuptools.command.build_ext import build_ext
from setuptools.command.install import install
from wheel.bdist_wheel import bdist_wheel

from settings import *

log = logging.getLogger()

ICU_DATA_PACKAGE_FOLDER = os.path.join(os.pardir, os.pardir, "stpyv8-icu")
ICU_DATA_V8_FILE_PATH = os.path.join("v8", "out.gn", "x64.release.sample", "icudtl.dat")


def exec_cmd(cmdline, *args, **kwargs):
    msg = kwargs.get("msg")
    cwd = kwargs.get("cwd", ".")
    output = kwargs.get("output")

    if msg:
        print(msg)

    cmdline = " ".join([cmdline] + list(args))

    proc = subprocess.Popen(
        cmdline,
        shell=kwargs.get("shell", True),
        cwd=cwd,
        env=kwargs.get("env"),
        stdout=subprocess.PIPE if output else None,
        stderr=subprocess.PIPE if output else None,
    )

    stdout, stderr = proc.communicate()

    succeeded = proc.returncode == 0

    if not succeeded:
        log.error("%s failed: code = %d", msg or "Execute command", proc.returncode)

        if output:
            log.debug(stderr)

    return succeeded, stdout, stderr if output else succeeded


def install_depot():
    if not os.path.exists(DEPOT_HOME):
        exec_cmd(
            "git clone --depth 1",
            DEPOT_GIT_URL,
            DEPOT_HOME,
            cwd=os.path.dirname(DEPOT_HOME),
            msg="Cloning depot tools",
        )

        exec_cmd(
            "update_depot_tools",
            cwd=os.path.dirname(DEPOT_HOME),
            msg="Updating depot tools",
        )

    # depot_tools updates itself automatically when running gclient tool
    if os.path.isfile(os.path.join(DEPOT_HOME, "gclient")):
        success, _stdout, __ = exec_cmd(
            os.path.join(DEPOT_HOME, "gclient"),
            "--version",
            cwd=DEPOT_HOME,
            output=True,
            msg="Found depot tools",
        )

        if not success:
            sys.exit(1)


def checkout_v8():
    install_depot()

    if not os.path.exists(V8_HOME):
        success, _, __ = exec_cmd(
            os.path.join(DEPOT_HOME, "fetch"),
            "--no-history",
            "v8",
            cwd=os.path.dirname(V8_HOME),
            msg="Fetching Google V8 code",
        )

        if not success:
            sys.exit(1)

    success, _, __ = exec_cmd(
        "git fetch --tags --quiet",
        cwd=V8_HOME,
        msg="Fetching the release tag information",
    )

    if not success:
        sys.exit(1)

    success, _, __ = exec_cmd(
        "git checkout", V8_GIT_TAG, cwd=V8_HOME, msg=f"Checkout Google V8 v{V8_GIT_TAG}"
    )

    if not success:
        sys.exit(1)

    success, _, __ = exec_cmd(
        os.path.join(DEPOT_HOME, "gclient"),
        "sync",
        "-D",
        "-j8",
        cwd=os.path.dirname(V8_HOME),
        msg="Syncing Google V8 code",
    )

    if not success:
        sys.exit(1)

    # On Linux, install additional dependencies, per
    # https://v8.dev/docs/build step 4
    if (
        sys.platform
        in (
            "linux",
            "linux2",
        )
        and v8_deps_linux
    ):
        success, _, __ = exec_cmd(
            "./v8/build/install-build-deps.sh",
            cwd=os.path.dirname(V8_HOME),
            msg="Installing additional linux dependencies",
        )

        if not success:
            sys.exit(1)


def pin_windows_sdk(sdk_include_dir=None):
    """Make Chromium's build scripts use a Windows SDK that is actually installed.

    build/toolchain/win/setup_toolchain.py and build/vs_toolchain.py hard-code one exact
    SDK_VERSION and fail if that SDK is missing, which is the case on hosted CI images.
    If the pinned SDK is not installed, pin the newest complete one that is.
    """
    if sdk_include_dir is None:
        if os.name != "nt":
            return

        sdk_include_dir = os.path.join(
            os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"),
            "Windows Kits",
            "10",
            "Include",
        )

    if not os.path.isdir(sdk_include_dir):
        return

    def complete(version):
        return all(
            os.path.isdir(os.path.join(sdk_include_dir, version, part))
            for part in ("um", "ucrt", "shared")
        )

    installed = sorted(
        (
            d
            for d in os.listdir(sdk_include_dir)
            if re.fullmatch(r"10\.0\.\d+\.\d+", d) and complete(d)
        ),
        key=lambda d: tuple(int(p) for p in d.split(".")),
    )

    if not installed:
        return

    pin_re = re.compile(r"^(SDK_VERSION\s*=\s*)'([^']*)'", re.MULTILINE)
    for rel in ("build/toolchain/win/setup_toolchain.py", "build/vs_toolchain.py"):
        path = os.path.join(V8_HOME, *rel.split("/"))
        if not os.path.exists(path):
            continue

        with open(path, newline="", encoding="utf-8") as f:
            text = f.read()

        match = pin_re.search(text)
        if not match or match.group(2) in installed:
            continue

        new_text = pin_re.sub(lambda m: f"{m.group(1)}'{installed[-1]}'", text)
        with open(path, "w", newline="", encoding="utf-8") as f:
            f.write(new_text)

        print(
            f"Windows SDK {match.group(2)} is not installed; pinned {rel} to {installed[-1]}"
        )

    # Chromium also hard-codes NTDDI_VERSION=NTDDI_WIN11_<codename> to match its pinned SDK.
    # An SDK that does not define that constant makes the preprocessor treat it as 0, which
    # hides most version-guarded Windows types (e.g. FILE_INFO_BY_HANDLE_CLASS).
    setup_toolchain = os.path.join(
        V8_HOME, "build", "toolchain", "win", "setup_toolchain.py"
    )
    gn_file = os.path.join(V8_HOME, "build", "config", "win", "BUILD.gn")

    if not (os.path.exists(setup_toolchain) and os.path.exists(gn_file)):
        return

    with open(setup_toolchain, newline="", encoding="utf-8") as f:
        used = pin_re.search(f.read())

    header = (
        os.path.join(sdk_include_dir, used.group(2), "shared", "sdkddkver.h")
        if used
        else None
    )
    if not header or not os.path.exists(header):
        return

    with open(header, encoding="utf-8", errors="ignore") as f:
        defined = {
            m.group(1): int(m.group(2), 16)
            for m in re.finditer(
                r"^\s*#\s*define\s+(NTDDI_WIN11_[A-Z0-9]+)\s+\(?(0x[0-9A-Fa-f]+)",
                f.read(),
                re.MULTILINE,
            )
        }

    if not defined:
        return

    with open(gn_file, newline="", encoding="utf-8") as f:
        gn_text = f.read()

    ntddi = re.search(r'"NTDDI_VERSION=(NTDDI_WIN11_[A-Z0-9]+)"', gn_text)
    if ntddi and ntddi.group(1) not in defined:
        newest = max(defined, key=defined.get)
        with open(gn_file, "w", newline="", encoding="utf-8") as f:
            f.write(gn_text.replace(ntddi.group(0), f'"NTDDI_VERSION={newest}"'))

        print(
            f"{ntddi.group(1)} is not defined by SDK {used.group(2)}; using {newest} in build/config/win/BUILD.gn"
        )


def build_v8():
    pin_windows_sdk()

    # cmd.exe does not treat single quotes as quoting, so use double quotes on Windows.
    # (The Windows GN args contain no embedded quotes; the POSIX ones do, e.g. target_cpu="x64".)
    quote = '"' if os.name == "nt" else "'"
    args = f"gen {os.path.join('out.gn', 'x64.release.sample')} --args={quote}{GN_ARGS}{quote}"
    success, _, __ = exec_cmd(
        os.path.join(DEPOT_HOME, "gn"),
        args,
        cwd=V8_HOME,
        msg=f"Generate build scripts for V8 (v{V8_GIT_TAG})",
    )

    if not success:
        sys.exit(1)

    success, _, __ = exec_cmd(
        os.path.join(DEPOT_HOME, "ninja"),
        f"-C {os.path.join('out.gn', 'x64.release.sample')} v8_monolith",
        cwd=V8_HOME,
        msg="Build V8 with ninja",
    )

    if not success:
        sys.exit(1)


def clean_stpyv8():
    build_folder = os.path.join(STPYV8_HOME, "build")

    if os.path.exists(os.path.join(build_folder)):
        shutil.rmtree(build_folder)


def prepare_v8():
    try:
        checkout_v8()
        build_v8()
        # clean_stpyv8()
    except Exception as e:  # noqa: BLE001
        log.error("Fail to checkout and build v8, %s", str(e))


class stpyv8_bdist_wheel(bdist_wheel):
    user_options = bdist_wheel.user_options + [
        ("skip-build-v8", None, "don't build v8")
    ]

    def initialize_options(self) -> None:
        bdist_wheel.initialize_options(self)

        self.skip_build_v8 = None

    def run(self):
        if not self.skip_build_v8:
            prepare_v8()

        bdist_wheel.run(self)


class stpyv8_build(build_ext):
    def run(self):
        V8_GIT_TAG = V8_GIT_TAG_STABLE

        build_ext.run(self)


class stpyv8_develop(build_ext):
    def run(self):
        V8_GIT_TAG = V8_GIT_TAG_MASTER
        prepare_v8()
        build_ext.run(self)


class stpyv8_install_v8(build_ext):
    def run(self):
        V8_GIT_TAG = V8_GIT_TAG_MASTER
        prepare_v8()


class stpyv8_build_no_v8(build_ext):
    def run(self):
        clean_stpyv8()
        build_ext.run(self)


class stpyv8_install(install):
    def run(self):
        self.skip_build = True
        install.run(self)


class stpyv8_checkout_v8(build_ext):
    def run(self):
        checkout_v8()


stpyv8 = Extension(
    name="_STPyV8",
    sources=[os.path.join("src", source) for source in source_files],
    define_macros=macros,
    include_dirs=include_dirs,
    library_dirs=library_dirs,
    libraries=libraries,
    extra_compile_args=extra_compile_args,
    extra_link_args=extra_link_args,
)

setup(
    name="stpyv8",
    version=STPYV8_VERSION,
    description="Python Wrapper for Google V8 Engine",
    long_description=open("README.md").read(),
    platforms=["Linux", "MacOS", "Windows"],
    author="Philip Syme, Angelo Dell'Aera",
    url="https://github.com/cloudflare/stpyv8",
    license="Apache License 2.0",
    py_modules=["STPyV8"],
    ext_modules=[stpyv8],
    install_requires=["importlib_resources; python_version < '3.10'"],
    setup_requires=["wheel"],
    data_files=[
        (
            ICU_DATA_PACKAGE_FOLDER,
            [ICU_DATA_V8_FILE_PATH],
        ),
    ],
    classifiers=[
        "Development Status :: 5 - Production/Stable",
        "Environment :: Plugins",
        "Intended Audience :: Developers",
        "Intended Audience :: System Administrators",
        "License :: OSI Approved :: Apache Software License",
        "Natural Language :: English",
        "Programming Language :: C++",
        "Programming Language :: Python",
        "Topic :: Internet",
        "Topic :: Internet :: WWW/HTTP",
        "Topic :: Software Development",
        "Topic :: Software Development :: Libraries :: Python Modules",
        "Topic :: Utilities",
        "Operating System :: POSIX :: Linux",
        "Operating System :: MacOS :: MacOS X",
        "Operating System :: Microsoft :: Windows",
        "Programming Language :: Python :: 3",
        "Programming Language :: Python :: 3.9",
        "Programming Language :: Python :: 3.10",
        "Programming Language :: Python :: 3.11",
        "Programming Language :: Python :: 3.12",
        "Programming Language :: Python :: 3.13",
        "Programming Language :: Python :: 3.14",
        "Programming Language :: Python :: 3.15",
    ],
    long_description_content_type="text/markdown",
    cmdclass=dict(
        bdist_wheel=stpyv8_bdist_wheel,
        build_ext=stpyv8_build,
        develop=stpyv8_develop,
        v8=stpyv8_install_v8,
        stpyv8=stpyv8_build_no_v8,
        install=stpyv8_install,
        checkout_v8=stpyv8_checkout_v8,
    ),
)
