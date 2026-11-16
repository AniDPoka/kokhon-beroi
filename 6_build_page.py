# STEP 6: Build the website.
# It copies page/template.html and puts the numbers from the other steps inside it.
# Run:  python 6_build_page.py     (after steps 4, 5, 8 and 9)
# Result: page/index.html  (open it in any browser)

page = open("page/template.html", encoding="utf-8").read()

page = page.replace("/*DATA*/", open("data/page_data.json").read())          # from step 4
page = page.replace("/*FORECAST*/", open("data/forecast_data.json").read())  # from step 5
page = page.replace("/*MORE*/", open("data/more_tests.json").read())         # from step 8
page = page.replace("/*SCORE*/", open("data/scorecard.json").read())         # from step 9

open("page/index.html", "w", encoding="utf-8").write(page)
print("Built page/index.html")
