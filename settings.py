import sys
import os
import platform

STPYV8_HOME = os.path.dirname(os.path.realpath(__file__))
DEPOT_HOME = os.environ.get("DEPOT_HOME", os.path.join(STPYV8_HOME, "depot_tools"))
V8_HOME = os.environ.get("V8_HOME", os.path.join(STPYV8_HOME, "v8"))

V8_GIT_URL = "https://chromium.googlesource.com/v8/v8.git"
V8_GIT_TAG_STABLE = "15.8.62.84"
V8_GIT_TAG_MASTER = "master"
V8_GIT_TAG = V8_GIT_TAG_STABLE
DEPOT_GIT_URL = "https://chromium.googlesource.com/chromium/tools/depot_tools.git"

STPYV8_VERSION = V8_GIT_TAG_STABLE

v8_deps_linux = os.environ.get("V8_DEPS_LINUX", "1") in ("1",)

os.environ["PATH"] = f"{os.environ.get('PATH', '')}:{DEPOT_HOME}"

gn_args = {
    "clang_use_chrome_plugins": "false",
    "dcheck_always_on": "false",
    "enable_rust": "false",
    # "is_asan": "false",
    "is_cfi": "false",
    "is_clang": "true",
    "is_component_build": "false",
    "is_debug": "true" if os.environ.get("STPYV8_DEBUG") else "false",
    "strip_debug_info": "true",
    "treat_warnings_as_errors": "false",
    # "use_clang_modules": "false",
    "use_custom_libcxx": "false",
    "use_rtti": "false",
    "use_sysroot": "false",
    "use_thin_archive": "false",
    "use_thin_lto": "false",
    "v8_deprecation_warnings": "false",
    "v8_enable_backtrace": "false",
    "v8_enable_builtins_optimization": "false" if platform.system() in ("Darwin", ) else "true",
    "v8_enable_cppgc": "true",
    "v8_enable_disassembler": "false",
    "v8_enable_ecma402_icu4x": "false",
    "v8_enable_gdbjit": "false",
    "v8_enable_i18n_support": "true",
    "v8_enable_pointer_compression": "false",
    "v8_enable_sandbox": "false",
    "v8_enable_snapshot_compression": "false",
    "v8_enable_temporal_support": "false",
    "v8_enable_test_features": "false",
    "v8_enable_31bit_smis_on_64bit_arch": "false",
    "v8_imminent_deprecation_warnings": "false",
    "v8_monolithic": "true",
    "v8_monolithic_for_shared_library": "true",
    "v8_use_external_startup_data": "false",
}


source_files = [
    "Exception.cpp",
    "Platform.cpp",
    "Isolate.cpp",
    "Context.cpp",
    "Engine.cpp",
    "Wrapper.cpp",
    "Locker.cpp",
    "Utils.cpp",
    "STPyV8.cpp",
]


macros = [("BOOST_PYTHON_STATIC_LIB", None)]
include_dirs = set()
library_dirs = set()
libraries = []
extra_compile_args = []
extra_link_args = []

include_dirs.add(os.path.join(V8_HOME, "include"))
library_dirs.add(
    os.path.join(V8_HOME, os.path.join("out.gn", "x64.release.sample", "obj"))
)

BOOST_PYTHON_LIB_SHORT = f"boost_python{sys.version_info.major}"
BOOST_PYTHON_LIB_LONG = f"boost_python{sys.version_info.major}{sys.version_info.minor}"

BOOST_PYTHON_UBUNTU_MATRIX = {
    "default": BOOST_PYTHON_LIB_LONG,
    "18.04": BOOST_PYTHON_LIB_SHORT,
    "20.04": f"{BOOST_PYTHON_LIB_SHORT}8",
    "22.04": f"{BOOST_PYTHON_LIB_SHORT}10",
}


def get_libboost_python_name():
    if not os.path.exists("/etc/lsb-release"):
        return BOOST_PYTHON_UBUNTU_MATRIX["default"]

    platform_info = {}

    with open("/etc/lsb-release", encoding="utf-8", mode="r") as fd:
        for line in fd.readlines():
            s = line.strip()
            p = s.split("=")

            if len(p) < 2:
                continue

            platform_info[p[0]] = p[1]

    if "DISTRIB_ID" not in platform_info:
        return BOOST_PYTHON_UBUNTU_MATRIX["default"]

    if platform_info["DISTRIB_ID"].lower() not in ("ubuntu",):
        return BOOST_PYTHON_UBUNTU_MATRIX["default"]

    release = platform_info["DISTRIB_RELEASE"]

    if release not in BOOST_PYTHON_UBUNTU_MATRIX:
        return BOOST_PYTHON_UBUNTU_MATRIX["default"]

    return BOOST_PYTHON_UBUNTU_MATRIX[release]


STPYV8_BOOST_PYTHON = os.getenv(
    "STPYV8_BOOST_PYTHON", default=get_libboost_python_name()
)

if os.name in ("nt",):
    include_dirs.add(os.path.join(V8_HOME, "include"))
    library_dirs.add(os.path.join(V8_HOME, "out.gn", "x64.release.sample", "obj"))

    if "BOOST_ROOT" in os.environ:
        include_dirs.add(os.environ.get("BOOST_ROOT"))
        library_dirs.add(os.path.join(os.environ["BOOST_ROOT"], "stage", "lib"))

    if "Python_ROOT_DIR" in os.environ:
        include_dirs.add(os.path.join(os.environ["Python_ROOT_DIR"], "include"))
        library_dirs.add(os.path.join(os.environ["Python_ROOT_DIR"], "libs"))

    libraries += ["winmm", "ws2_32", "Advapi32", "dbghelp", "v8_monolith"]
    extra_compile_args += [
        "/O2",
        "/GL",
        "/MT",
        "/EHsc",
        "/Gy",
        "/Zi",
        "/std:c++20",
        "/Zc:__cplusplus",
    ]
    extra_link_args += ["/DLL", "/OPT:REF", "/OPT:ICF", "/MACHINE:X64"]
    macros += [
        ("HAVE_SNPRINTF", None),
    ]

    os.environ["DEPOT_TOOLS_WIN_TOOLCHAIN"] = "0"

elif os.name in ("posix",):
    libraries = [
        "boost_iostreams",
        "boost_filesystem",
        "v8_monolith",
        STPYV8_BOOST_PYTHON.replace(".", ""),
    ]

    extra_compile_args.append("-Wno-strict-aliasing")
    extra_compile_args.append("-Wno-array-bounds")
    extra_compile_args.append("-DCPPGC_CAGED_HEAP")

    if platform.system() in ("Linux",):
        os.environ["AR"]="llvm-ar"
        os.environ["NM"]="llvm-nm"
        os.environ["RANLIB"]="llvm-ranlib"
        os.environ["ARCHFLAGS"]="-arch x86_64"

        libraries.append("rt")
        libraries.append("atomic")

        extra_compile_args.append("-std=c++2a")
        extra_compile_args.append("-Wno-comment")

        extra_link_args.append("-L/usr/lib/x86_64-linux-gnu")
        extra_link_args.append("-L/usr/local/lib")
        extra_link_args.append("-fuse-ld=lld")
    else:
        os.environ["MACOSX_DEPLOYMENT_TARGET"]="26.0"

        extra_compile_args.append("-std=c++20")
        extra_compile_args.append("-stdlib=libc++")
        extra_compile_args.append("-Wno-macro-redefined")

        extra_link_args.append("-stdlib=libc++")
        extra_link_args.append("-headerpad_max_install_names")

        # include_dirs.add("/opt/homebrew/Cellar/boost/1.92.0/include")


if platform.system() == "Windows":
    # V8's libclang-based "metagen" step fails to extract object layouts under the MSVC ABI
    # (e.g. "v8::internal::ExtendedMap: fields end at 73, class size is 76"). V8 supports
    # switching it off to fall back to the Torque-generated instance types and layouts.
    gn_args["v8_use_metagen"] = "false"

GN_ARGS = " ".join(f"{key}={value}" for key, value in gn_args.items())

if platform.system() in ("Linux",):
    GN_ARGS += ' target_cpu="x64" v8_target_cpu="x64"'

include_dirs = list(include_dirs)
library_dirs = list(library_dirs)
