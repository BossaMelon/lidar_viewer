from setuptools import Extension, setup
import pybind11


setup(
    ext_modules=[
        Extension(
            "hesai_viewer._p128_native",
            [
                "native/p128_native.cpp",
                "native/hesai_p128.cpp",
            ],
            include_dirs=[pybind11.get_include(), "native"],
            language="c++",
            extra_compile_args=["-std=c++17", "-O3"],
        )
    ]
)
