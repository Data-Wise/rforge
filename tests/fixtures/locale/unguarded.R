testthat::test_that("accepted locale must affect ordering (planted defect)", {
  testthat::expect_identical(Sys.setlocale("LC_COLLATE", "en_US.UTF-8"), "en_US.UTF-8")
  testthat::expect_identical(sort(c("a", "B")), c("a", "B"))
})
