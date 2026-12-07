library(testthat)
library(crantestsfix)

# Hosted (CRAN-like) runs use a two-file smoke subset; local runs use all files.
test_check("crantestsfix",
           filter = if (!identical(Sys.getenv("NOT_CRAN"), "true")) "^(alpha|beta)")
