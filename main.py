import streamlit as st
import assemblyai as aai
import google.generativeai as genai
import os
from dotenv import load_dotenv
import time
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, PageBreak
from reportlab.lib.enums import TA_LEFT, TA_CENTER
import markdown2
import re

# Load environment variables
load_dotenv()

# Configure APIs - Support both .env (local) and Streamlit secrets (cloud)
try:
    # Try Streamlit secrets first (for cloud deployment)
    if hasattr(st, 'secrets'):
        aai.settings.api_key = st.secrets.get("assembly_api_key", os.getenv("assembly_api_key"))
        genai.configure(api_key=st.secrets.get("gemini_api_key", os.getenv("gemini_api_key")))
    else:
        # Fallback to .env (for local development)
        aai.settings.api_key = os.getenv("assembly_api_key")
        genai.configure(api_key=os.getenv("gemini_api_key"))
except Exception as e:
    st.error(f"Error configuring APIs: {e}")

def get_prompts():
    try:
        with open(".txt", "r", encoding="utf-8") as f:
            content = f.read()
            parts = content.split("You are a medical documentation assistant.")
            if len(parts) >= 2:
                soap_prompt = parts[0] + parts[1].split("HISTORY & PHYSICAL")[0]
                hp_prompt = "You are a medical documentation assistant." + parts[2] if len(parts) > 2 else parts[1]
                return soap_prompt, hp_prompt
            return content, content
    except FileNotFoundError:
        default = "Please provide a prompt in .txt file."
        return default, default

def transcribe_audio(audio_file):
    transcriber = aai.Transcriber()
    config = aai.TranscriptionConfig(speaker_labels=True)
    
    temp_file = f"temp_audio_{int(time.time())}.mp3"
    with open(temp_file, "wb") as f:
        f.write(audio_file.getbuffer())
        
    transcript = transcriber.transcribe(temp_file, config)
    
    try:
        os.remove(temp_file)
    except:
        pass
    
    return transcript

def generate_soap_note(transcript_text):
    model = genai.GenerativeModel('gemini-flash-latest')
    soap_prompt, _ = get_prompts()
    full_prompt = soap_prompt.replace("{{TRANSCRIPT_HERE}}", transcript_text)
    response = model.generate_content(full_prompt)
    return response.text

def generate_hp_note(transcript_text):
    model = genai.GenerativeModel('gemini-flash-latest')
    _, hp_prompt = get_prompts()
    full_prompt = hp_prompt.replace("{{TRANSCRIPT_HERE}}", transcript_text)
    response = model.generate_content(full_prompt)
    return response.text

def format_note_for_display(note_text):
    """Format the note text into structured HTML for better display"""
    lines = note_text.split('\n')
    formatted_html = '<div class="note-container">'
    
    for line in lines:
        line = line.strip()
        if not line:
            continue
            
        # Main headers (SOAP NOTE, H&P, etc.)
        if line.isupper() and len(line) < 50:
            formatted_html += f'<h2 class="note-title">{line}</h2>'
        # Section headers (S - Subjective, Patient Name:, etc.)
        elif line.startswith(('S –', 'O –', 'A –', 'P –', 'HISTORY', 'PHYSICAL', 'ASSESSMENT', 'PLAN')):
            formatted_html += f'<h3 class="section-header">{line}</h3>'
        # Bullet points
        elif line.startswith('•'):
            formatted_html += f'<div class="bullet-point">{line}</div>'
        # Field labels (Patient Name:, DOB:, etc.)
        elif ':' in line and len(line.split(':')[0]) < 40:
            parts = line.split(':', 1)
            formatted_html += f'<div class="field-line"><strong>{parts[0]}:</strong> {parts[1] if len(parts) > 1 else ""}</div>'
        # Regular text
        else:
            formatted_html += f'<div class="regular-text">{line}</div>'
    
    formatted_html += '</div>'
    return formatted_html

def create_pdf(note_text, filename, title):
    """Create a PDF from the note text"""
    pdf_file = f"{filename}.pdf"
    doc = SimpleDocTemplate(pdf_file, pagesize=letter,
                           rightMargin=72, leftMargin=72,
                           topMargin=72, bottomMargin=18)
    
    story = []
    styles = getSampleStyleSheet()
    
    # Custom styles
    title_style = ParagraphStyle(
        'CustomTitle',
        parent=styles['Heading1'],
        fontSize=18,
        textColor='#1e40af',
        spaceAfter=30,
        alignment=TA_CENTER
    )
    
    heading_style = ParagraphStyle(
        'CustomHeading',
        parent=styles['Heading2'],
        fontSize=14,
        textColor='#4F46E5',
        spaceAfter=12,
        spaceBefore=12
    )
    
    body_style = ParagraphStyle(
        'CustomBody',
        parent=styles['BodyText'],
        fontSize=11,
        spaceAfter=6
    )
    
    # Add title
    story.append(Paragraph(title, title_style))
    story.append(Spacer(1, 0.2*inch))
    
    # Process content
    lines = note_text.split('\n')
    for line in lines:
        line = line.strip()
        if not line:
            story.append(Spacer(1, 0.1*inch))
            continue
        
        # Escape special characters for ReportLab
        line = line.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
        
        if line.isupper() and len(line) < 50:
            story.append(Paragraph(line, heading_style))
        elif line.startswith(('S –', 'O –', 'A –', 'P –', 'HISTORY', 'PHYSICAL', 'ASSESSMENT', 'PLAN')):
            story.append(Paragraph(f"<b>{line}</b>", heading_style))
        else:
            story.append(Paragraph(line, body_style))
    
    doc.build(story)
    
    with open(pdf_file, 'rb') as f:
        pdf_data = f.read()
    
    try:
        os.remove(pdf_file)
    except:
        pass
    
    return pdf_data

def create_html(note_text, title):
    """Create an HTML file from the note text"""
    html_content = f"""
    <!DOCTYPE html>
    <html lang="en">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>{title}</title>
        <style>
            body {{
                font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
                max-width: 900px;
                margin: 40px auto;
                padding: 20px;
                background-color: #f9fafb;
                color: #1f2937;
            }}
            .container {{
                background-color: white;
                padding: 40px;
                border-radius: 12px;
                box-shadow: 0 4px 6px rgba(0, 0, 0, 0.1);
            }}
            h1 {{
                color: #1e40af;
                text-align: center;
                border-bottom: 3px solid #4F46E5;
                padding-bottom: 15px;
                margin-bottom: 30px;
            }}
            h2 {{
                color: #4F46E5;
                margin-top: 25px;
                margin-bottom: 15px;
                font-size: 1.5em;
            }}
            h3 {{
                color: #6366f1;
                margin-top: 20px;
                margin-bottom: 10px;
            }}
            .field-line {{
                margin: 8px 0;
                line-height: 1.6;
            }}
            .bullet-point {{
                margin: 6px 0 6px 20px;
                line-height: 1.6;
            }}
            .regular-text {{
                margin: 6px 0;
                line-height: 1.6;
            }}
            strong {{
                color: #374151;
            }}
        </style>
    </head>
    <body>
        <div class="container">
            <h1>{title}</h1>
            {format_note_for_display(note_text)}
        </div>
    </body>
    </html>
    """
    return html_content

# Page Config
st.set_page_config(layout="wide", page_title="AI Scribe", page_icon="📝")

# Custom CSS for styling
st.markdown("""
<style>
    .stApp {
        background-color: #ffffff;
        color: #1f1f1f;
    }
    .stButton>button {
        background-color: #4F46E5;
        color: white;
        border-radius: 8px;
        border: none;
        padding: 0.5rem 1rem;
        font-weight: 500;
    }
    .stButton>button:hover {
        background-color: #4338ca;
    }
    .stDownloadButton>button {
        background-color: #10b981;
        color: white;
        border-radius: 8px;
        padding: 0.5rem 1rem;
        font-weight: 500;
    }
    .stDownloadButton>button:hover {
        background-color: #059669;
    }
    .transcript-box {
        border: 1px solid #e5e7eb;
        border-radius: 8px;
        padding: 1rem;
        margin-bottom: 1rem;
        background-color: #f9fafb;
    }
    .speaker-label {
        font-weight: bold;
        font-size: 0.8rem;
        padding: 2px 6px;
        border-radius: 4px;
        margin-right: 8px;
    }
    .speaker-A { background-color: #dbeafe; color: #1e40af; }
    .speaker-B { background-color: #d1fae5; color: #065f46; }
    
    /* Professional note styling */
    .note-container {
        background-color: white;
        padding: 2rem;
        border-radius: 12px;
        box-shadow: 0 2px 8px rgba(0, 0, 0, 0.1);
        margin: 1rem 0;
    }
    .note-title {
        color: #1e40af;
        font-size: 1.8em;
        font-weight: 700;
        text-align: center;
        border-bottom: 3px solid #4F46E5;
        padding-bottom: 15px;
        margin-bottom: 25px;
    }
    .section-header {
        color: #4F46E5;
        font-size: 1.3em;
        font-weight: 600;
        margin-top: 20px;
        margin-bottom: 12px;
        padding-left: 10px;
        border-left: 4px solid #4F46E5;
    }
    .field-line {
        margin: 8px 0;
        padding-left: 15px;
        line-height: 1.6;
    }
    .bullet-point {
        margin: 6px 0 6px 30px;
        line-height: 1.6;
    }
    .regular-text {
        margin: 6px 0;
        padding-left: 15px;
        line-height: 1.6;
    }
    .download-section {
        background-color: #f3f4f6;
        padding: 1.5rem;
        border-radius: 8px;
        margin-top: 1rem;
    }
</style>
""", unsafe_allow_html=True)

# Sidebar
with st.sidebar:
    if st.button("🔄 Start over", type="secondary", use_container_width=True):
        for key in list(st.session_state.keys()):
            del st.session_state[key]
        st.rerun()
    
    st.markdown("### 📊 Metadata")
    if 'transcript' in st.session_state:
        st.text_input("Transcript ID", value=st.session_state.transcript.id[:20] + "...", disabled=True)
        st.text_input("Model", value="Universal", disabled=True)
        st.text_input("Region", value="US", disabled=True)
        st.text_input("Language", value="Automatic Detection", disabled=True)
    else:
        st.text_input("Transcript ID", value="Not generated yet", disabled=True)
        st.text_input("Model", value="Universal", disabled=True)
        st.text_input("Region", value="US", disabled=True)
        st.text_input("Language", value="Automatic Detection", disabled=True)

# Main Content
col1, col2 = st.columns([3, 1])
with col1:
    st.title("🏥 AI Scribe Interface")
with col2:
    st.markdown("💳 Credits: **$49.67**")

# Tabs
tab1, tab2, tab3 = st.tabs(["📝 Transcript", "💻 Code", "📄 API Response"])

with tab1:
    uploaded_file = st.file_uploader("Upload Audio", type=['mp3', 'wav', 'm4a'])
    
    if uploaded_file:
        st.audio(uploaded_file)
        
        if st.button("🎯 Transcribe & Generate Notes"):
            with st.spinner("🎤 Transcribing audio..."):
                try:
                    transcript = transcribe_audio(uploaded_file)
                    st.session_state.transcript = transcript
                    st.session_state.transcript_text = transcript.text
                    
                    with st.spinner("📋 Generating SOAP Note..."):
                        soap_note = generate_soap_note(transcript.text)
                        st.session_state.soap_note = soap_note
                    
                    with st.spinner("📋 Generating H&P Note..."):
                        hp_note = generate_hp_note(transcript.text)
                        st.session_state.hp_note = hp_note
                    
                    st.success("✅ Notes generated successfully!")
                        
                except Exception as e:
                    st.error(f"❌ An error occurred: {e}")
                    import traceback
                    st.error(traceback.format_exc())

    if 'transcript' in st.session_state:
        st.markdown("### 💬 Transcript")
        for utterance in st.session_state.transcript.utterances:
            speaker_class = "speaker-A" if utterance.speaker == "A" else "speaker-B"
            st.markdown(f"""
            <div class="transcript-box">
                <span class="speaker-label {speaker_class}">SPEAKER {utterance.speaker}</span>
                <span>{utterance.text}</span>
            </div>
            """, unsafe_allow_html=True)

with tab2:
    st.code("""
import assemblyai as aai
import google.generativeai as genai

# Transcription
transcriber = aai.Transcriber()
config = aai.TranscriptionConfig(speaker_labels=True)
transcript = transcriber.transcribe("./audio.mp3", config)

# Generation
model = genai.GenerativeModel('gemini-flash-latest')
response = model.generate_content(prompt + transcript.text)
print(response.text)
    """, language="python")

with tab3:
    if 'soap_note' in st.session_state and 'hp_note' in st.session_state:
        st.markdown("## 📋 Generated Medical Notes")
        
        # SOAP Note Section
        st.markdown("### 🩺 SOAP Note")
        st.markdown(format_note_for_display(st.session_state.soap_note), unsafe_allow_html=True)
        
        st.markdown('<div class="download-section">', unsafe_allow_html=True)
        st.markdown("**📥 Download SOAP Note:**")
        col1, col2, col3 = st.columns(3)
        
        with col1:
            st.download_button(
                label="📄 TXT",
                data=st.session_state.soap_note,
                file_name="soap_note.txt",
                mime="text/plain",
                key="download_soap_txt"
            )
        
        with col2:
            pdf_data = create_pdf(st.session_state.soap_note, "soap_note", "SOAP Note")
            st.download_button(
                label="📕 PDF",
                data=pdf_data,
                file_name="soap_note.pdf",
                mime="application/pdf",
                key="download_soap_pdf"
            )
        
        with col3:
            html_data = create_html(st.session_state.soap_note, "SOAP Note")
            st.download_button(
                label="🌐 HTML",
                data=html_data,
                file_name="soap_note.html",
                mime="text/html",
                key="download_soap_html"
            )
        st.markdown('</div>', unsafe_allow_html=True)
        
        st.markdown("---")
        
        # H&P Note Section
        st.markdown("### 🏥 H&P Note")
        st.markdown(format_note_for_display(st.session_state.hp_note), unsafe_allow_html=True)
        
        st.markdown('<div class="download-section">', unsafe_allow_html=True)
        st.markdown("**📥 Download H&P Note:**")
        col1, col2, col3 = st.columns(3)
        
        with col1:
            st.download_button(
                label="📄 TXT",
                data=st.session_state.hp_note,
                file_name="hp_note.txt",
                mime="text/plain",
                key="download_hp_txt"
            )
        
        with col2:
            pdf_data = create_pdf(st.session_state.hp_note, "hp_note", "History & Physical Note")
            st.download_button(
                label="📕 PDF",
                data=pdf_data,
                file_name="hp_note.pdf",
                mime="application/pdf",
                key="download_hp_pdf"
            )
        
        with col3:
            html_data = create_html(st.session_state.hp_note, "History & Physical Note")
            st.download_button(
                label="🌐 HTML",
                data=html_data,
                file_name="hp_note.html",
                mime="text/html",
                key="download_hp_html"
            )
        st.markdown('</div>', unsafe_allow_html=True)
        
    else:
        st.info("💡 Upload an audio file and click 'Transcribe & Generate Notes' to see the results here.")
