# Sample lists

Sample JSON lists for testing feed readers and list views.

- `tools/` holds the scripts and the source lists.
- The `feeds` branch holds the generated files. It is rebuilt often and replaced each time.

The files change all the time and have no stable format. Don't rely on them.

## Where things come from

- Openings: employers' own career pages, read from the public job feeds of their hiring systems, and the job boards
  named in `tools/sources.json`. Every opening links to the original page. Only short facts are kept, never the post's text.
- The first list of employers' boards was drawn from the
  [ATS job boards directory](https://github.com/storesignalhq/ats-job-boards) (CC BY 4.0),
  [ats-scrapers](https://github.com/kalil0321/ats-scrapers) (MIT) and [openroles](https://github.com/datascry/openroles) (MIT),
  then each board was tested and filtered.
- Towns: [GeoNames](https://www.geonames.org/) (CC BY 4.0).
- Official pay (`tools/official_pay.py`): US Bureau of Labor Statistics and US Department of Labor (public domain),
  Office for National Statistics (Open Government Licence v3.0), Eurostat.
- Visa sponsors: UK Home Office register, Dutch IND register, US Department of Labor filings.
