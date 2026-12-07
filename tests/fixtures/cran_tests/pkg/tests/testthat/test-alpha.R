test_that("value is one", {
  expect_equal(fixture_value(), 1)
})

test_that("local only check", {
  skip_on_cran()
  expect_equal(fixture_value(), 1)
})
