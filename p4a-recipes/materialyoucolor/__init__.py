"""Custom python-for-android recipe upgrading materialyoucolor to 3.1.0 for KivyMD 2.0.0."""

from pythonforandroid.recipe import PyProjectRecipe


class MaterialyoucolorRecipe(PyProjectRecipe):
    stl_lib_name = "c++_shared"
    version = "3.1.0"
    url = "https://github.com/T-Dynamos/materialyoucolor-python/releases/download/v{version}/materialyoucolor-{version}.tar.gz"
    hostpython_prerequisites = ["pybind11>=2.11.0"]

    def get_recipe_env(self, arch, **kwargs):
        env = super().get_recipe_env(arch, **kwargs)
        env["LDCXXSHARED"] = env["CXX"] + " -shared"
        return env


recipe = MaterialyoucolorRecipe()
