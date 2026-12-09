import streamlit as st
import requests
import sqlite3
import json
from datetime import datetime
from google import genai
from google.genai import types

# ==============================================================================
# 1. MOBİL / IPAD UYGULAMA GÖRÜNÜMÜ
# ==============================================================================
st.set_page_config(
    page_title="BetQuant AI • 7 Analist",
    page_icon="🎯",
    layout="centered",
    initial_sidebar_state="collapsed"
)

st.markdown("""
<style>
    @import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&family=JetBrains+Mono:wght@600;700&display=swap');

    #MainMenu, footer, header {visibility: hidden;}
    .block-container {
        max-width: 540px !important;
        padding-top: 1.2rem !important;
        padding-bottom: 3rem !important;
        padding-left: 1rem !important;
        padding-right: 1rem !important;
    }

    .stApp {
        background-color: #090B10;
        color: #F3F4F6;
        font-family: 'Plus Jakarta Sans', sans-serif;
    }

    .app-topbar {
        display: flex;
        justify-content: space-between;
        align-items: center;
        padding: 12px 16px;
        background: #121620;
        border: 1px solid #1F2633;
        border-radius: 16px;
        margin-bottom: 16px;
    }
    .app-logo {
        font-weight: 800;
        font-size: 1.1rem;
        letter-spacing: -0.02em;
        color: #FFFFFF;
    }
    .app-badge {
        font-family: 'JetBrains Mono', monospace;
        
