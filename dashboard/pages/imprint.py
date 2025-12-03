"""Imprint page - Legal information."""

import streamlit as st

st.set_page_config(
    page_title="Imprint - AI OSS Impact Study",
    page_icon="📊",
    layout="wide",
)

# Load Martel font
st.markdown(
    '<link href="https://fonts.googleapis.com/css2?family=Martel:wght@400;600;700&display=swap" rel="stylesheet">',
    unsafe_allow_html=True,
)

# Custom styling
st.markdown(
    """
    <style>
    /* Hide auto-generated page links */
    [data-testid="stSidebarNav"] {display: none;}

    /* Martel font for text elements */
    html, body, [class*="css"], .stApp, .stMarkdown, p {
        font-family: 'Martel', serif !important;
    }

    h1, h2, h3, h4, h5, h6 {
        font-family: 'Martel', serif !important;
        font-weight: 700 !important;
    }

    /* Hide Streamlit branding */
    footer {visibility: hidden;}
    #MainMenu {visibility: hidden;}
    </style>
    """,
    unsafe_allow_html=True,
)


def render() -> None:
    """Render the imprint page."""
    st.title("Imprint")

    st.markdown(
        """
        ## Information according to § 5 TMG

        **KotaiCode GmbH**

        Saalburgstraße 49
        60385 Frankfurt am Main
        Germany

        ---

        ## Contact

        Phone: +49 176 23590262
        Email: [core@kotaico.de](mailto:core@kotaico.de)

        ---

        ## Represented by

        Managing Directors: Herr Leicher, Dr Sadanandan

        ---

        ## Register Entry

        Registered in the Commercial Register.
        Registration Court: Amtsgericht Frankfurt am Main
        Registration Number: HRB 106940

        ---

        ## Responsible for Content (§ 55 Abs. 2 RStV)

        Herr Leicher, Dr Sadanandan
        Saalburgstraße 49
        60385 Frankfurt am Main
        Germany

        ---

        ## EU Dispute Resolution

        The European Commission provides a platform for online dispute resolution (OS):
        [https://ec.europa.eu/consumers/odr](https://ec.europa.eu/consumers/odr)

        Our email address can be found above.

        ---

        ## Consumer Dispute Resolution

        We are not willing or obliged to participate in dispute resolution proceedings
        before a consumer arbitration board.

        ---

        [← Back to Dashboard](/)
        """
    )


# Render when accessed directly
render()
