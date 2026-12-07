collation_is_c <- function() identical(sort(c("a", "B")), c("B", "a"))

testthat::test_that("guard skips if requested collation is ignored", {
  testthat::expect_identical(Sys.setlocale("LC_COLLATE", "en_US.UTF-8"), "en_US.UTF-8")
  testthat::skip_if(collation_is_c(), "requested locale not honored")
  testthat::expect_identical(sort(c("a", "B")), c("a", "B"))
})

testthat::test_that("UTF-8 character handling is retained", {
  testthat::expect_true(isTRUE(l10n_info()[["UTF-8"]]))
  testthat::expect_identical(nchar("café 日本語", type = "chars"), 8L)
  testthat::expect_identical(enc2utf8("café"), "café")
  testthat::expect_identical(Sys.getlocale("LC_COLLATE"), "C")
})
