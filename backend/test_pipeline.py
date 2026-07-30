import sys
sys.path.insert(0, '.')

from app.services.latex_service import parse_latex_resume
from app.services.jd_service import analyze_jd
from app.services.match_service import match_resume_to_jd, flatten_resume_text
from app.services.resume_parser_service import parse_latex_resume as p2

resume = parse_latex_resume('base_resume-2.tex')
assert resume['name'] == 'Yasho Mouli Karpurapu'
assert resume['email'] == 'yashomoulik@gmail.com'
assert len(resume['summary']) > 50
assert len(resume['experience']) == 3
assert len(resume['projects']) == 2
assert len(resume['skills']) > 20
assert len(resume['education']) == 2
print('PARSE TEST: PASSED')

jd = analyze_jd('Software Engineer. Requires Python, FastAPI, PostgreSQL, Docker, REST APIs.')
text = flatten_resume_text(resume)
assert len(text) > 500
match = match_resume_to_jd(resume, jd)
assert match['overall_score'] > 0
assert match['keyword_coverage'] > 0
print('MATCH TEST: PASSED score=' + str(match['overall_score']) + ' coverage=' + str(match['keyword_coverage']))

r2 = p2('base_resume-2.tex')
assert r2['name'] == 'Yasho Mouli Karpurapu'
print('SHIM TEST: PASSED')
print('ALL TESTS PASSED')
