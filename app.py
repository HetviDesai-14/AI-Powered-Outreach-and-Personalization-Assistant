"""ContextMail • single-user local Streamlit app."""
import hashlib
import json
import streamlit as st
import chromadb
from posting import fetch
from workflow import ROOT, EXAMPLES, Models, Preview, build

st.set_page_config(page_title='ContextMail', page_icon='✉', layout='wide')
st.markdown("""<style>
.block-container{max-width:1180px;padding-top:3rem}
h1,h2,h3{letter-spacing:-.04em}
div[data-testid="stVerticalBlockBorderWrapper"]{background:#fff}
div[data-testid="stCaptionContainer"]{color:#516575}
</style>""",unsafe_allow_html=True)


@st.cache_resource
def database():
    return chromadb.PersistentClient(path=str(ROOT/'.contextmail'))


def key(data):
    return hashlib.sha256(json.dumps(data,sort_keys=True).encode()).hexdigest()[:16]


def load():
    st.session_state.pop('result',None)
    st.session_state.pop('draft',None)
    st.session_state.text=''
    st.session_state.error=''
    try:
        if st.session_state.source=='Job URL':
            st.session_state.text=fetch(st.session_state.url.strip())
        else:
            st.session_state.text=EXAMPLES[st.session_state.example]
    except Exception as exc:
        st.session_state.error=f'{exc} You can paste the posting below.'


st.title('ContextMail')
st.caption('B2B OUTREACH   /   From a hiring signal to a relevant introduction')
mode=st.radio('Engine',['Offline preview','Llama 3.1 + Ollama'],horizontal=True)
preview=mode=='Offline preview'
if preview:
    st.info('Preview uses hash vectors and an English template. Switch to Llama 3.1 for semantic search, requirement extraction and custom writing.')
else:
    st.caption('Local models · llama3.1:8b for writing and nomic-embed-text for retrieval')
st.caption('Sample portfolio entries are fictional. Replace data/portfolio.json before using a draft.')
st.caption('Drafting aid only: nothing is sent. Before contacting anyone, check e-mail marketing and data protection rules (for example GDPR and, in Germany, UWG §7), the site terms and robots.txt.')
ss=st.session_state
ss.setdefault('text','')
ss.setdefault('error','')
with st.container(border=True):
    st.subheader('01   Job posting')
    source=st.radio('Input',['Job URL','Paste text','Sample'],horizontal=True,key='source')
    if source=='Job URL':
        st.text_input('Public job posting URL',key='url',placeholder='https://company.example/jobs/…')
        st.button('Load posting',on_click=load)
        st.caption('Click Load posting after entering the URL. Only the reviewed text below will be indexed.')
    elif source=='Sample':
        st.selectbox('Example industry',list(EXAMPLES),key='example')
        st.button('Load example',on_click=load)
    if ss.error:
        st.warning(ss.error)
    text=st.text_area('Review or replace the job description',key='text',height=160,max_chars=24000)
    domain=st.selectbox('Search portfolio within',['All',*EXAMPLES])
    incoming=key([mode,text,domain])
    if st.button('Analyze & retrieve',type='primary'):
        ss.pop('result',None)
        ss.pop('draft',None)
        try:
            with st.spinner('Indexing and retrieving evidence…'):
                g,_=build(database(),Preview() if preview else Models())
                ss.result=(incoming,g.invoke({'posting':text,'domain':domain}))
        except Exception as exc:
            st.error(str(exc))
if ss.get('result',(None,))[0]!=incoming:
    st.stop()
r=ss.result[1]
with st.container(border=True):
    st.subheader('02   Check the evidence')
    st.caption(f"{r['count']} job chunks stored · {len(r['passages'])} retrieved · correct any extraction errors below")
    left,right=st.columns(2)
    with left:
        brief={k:st.text_input(k.title(),r['brief'][k],key=k+incoming) for k in ['company','role']}
        brief['needs']=st.text_area('Business needs',r['brief']['needs'],key='needs'+incoming)
        with st.expander('Retrieved job passages'):
            for passage in r['passages']:
                st.text(passage)
    with right:
        st.write('**Choose evidence for the email**')
        st.caption('Select only genuinely relevant examples. Leave all unchecked for a discovery email.')
        choices=[]
        for item in r['matches']:
            if st.checkbox(item['title'],key=item['id']+incoming):
                choices.append(item['id'])
            st.caption(item['domain']+' · '+item['summary'])
        if not r['matches']:
            st.warning('No examples in this domain.')
    if brief['needs']!=r['brief']['needs']:
        st.caption('Editing requirements changes the draft brief. To get new matches, edit the original posting and analyze again.')
with st.container(border=True):
    st.subheader('03   Personalize your message')
    a,b=st.columns(2)
    sender=a.text_input('Sender','Your name')
    recipient=b.text_input('Recipient','Hiring team')
    purpose=a.selectbox('Goal',['Introduce our services','Offer a pilot','Request a discovery call'],disabled=preview)
    tone=b.selectbox('Tone',['Professional','Warm','Direct'],disabled=preview)
    language=a.selectbox('Language',['English','German'],disabled=preview)
    words=b.select_slider('Target word limit',[75,100,150,200],value=100,disabled=preview)
    cta=st.text_input('Call to action','Would you be open to a short call next week?')
    extra=st.text_input('Additional writing instructions',placeholder='Focus on onboarding. Avoid buzzwords.',disabled=preview)
    options=dict(sender=sender,recipient=recipient,purpose=purpose,tone=tone,language=language,words=words,cta=cta,extra=extra)
    request=key([incoming,brief,choices,options])
    if st.button('Draft email',type='primary'):
        try:
            with st.spinner('Drafting…'):
                _,g=build(database(),Preview() if preview else Models())
                out=g.invoke(dict(brief=brief,choices=choices,options=options,matches=r['matches']))
                ss.draft=(request,out)
                ss.edit_subject=out['email']['subject']
                ss.edit_body=out['email']['body']
        except Exception as exc:
            st.error(str(exc))
if ss.get('draft',(None,))[0]==request:
    st.subheader('04   Review & export')
    for warning in ss.draft[1]['warnings']:
        st.warning(warning)
    subject=st.text_input('Subject',key='edit_subject')
    mail=st.text_area('Editable message',key='edit_body',height=260)
    st.caption(f'{len(mail.split())} words · Check every claim and replace sample identities before use.')
    st.download_button('Download draft',f'Subject: {subject}\n\n{mail}','outreach.txt','text/plain')
