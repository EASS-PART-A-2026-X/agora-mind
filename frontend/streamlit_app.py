import string

import streamlit as st

import api

# The night theme (CLAUDE.md, Design). One static string; colors and fonts
# are in .streamlit/config.toml. The base64 parts are inline SVG ornaments.
CSS = (
    "<style>\n"
    "/* socratic-mind night theme. Colors and fonts live in config.toml; this string "
    "adds the scene. */\n"
    '[data-testid="stApp"] {\n'
    '  background: #141E38 url("data:image/svg+xml;base64,'
    "PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHZpZXdCb3g9IjAgMCAxNjAwIDEw"
    "MDAiCiAgICAgIHByZXNlcnZlQXNwZWN0UmF0aW89InhNaWRZTWF4IHNsaWNlIj4KICAgICAgPGRlZnM+"
    "CiAgICAgICAgPGxpbmVhckdyYWRpZW50IGlkPSJza3kiIHgxPSIwIiB5MT0iMCIgeDI9IjAiIHkyPSIx"
    "Ij4KICAgICAgICAgIDxzdG9wIG9mZnNldD0iMCIgc3RvcC1jb2xvcj0iIzBEMTUzMCIvPgogICAgICAg"
    "ICAgPHN0b3Agb2Zmc2V0PSIuNTUiIHN0b3AtY29sb3I9IiMxNDFFMzgiLz4KICAgICAgICAgIDxzdG9w"
    "IG9mZnNldD0iLjgiIHN0b3AtY29sb3I9IiMzQTNFNjIiLz4KICAgICAgICAgIDxzdG9wIG9mZnNldD0i"
    "MSIgc3RvcC1jb2xvcj0iIzdBNUU1QSIvPgogICAgICAgIDwvbGluZWFyR3JhZGllbnQ+CiAgICAgICAg"
    "PHJhZGlhbEdyYWRpZW50IGlkPSJnbG93IiBjeD0iLjUiIGN5PSIuNSIgcj0iLjUiPgogICAgICAgICAg"
    "PHN0b3Agb2Zmc2V0PSIwIiBzdG9wLWNvbG9yPSIjRTBCNDVDIiBzdG9wLW9wYWNpdHk9Ii4zNSIvPgog"
    "ICAgICAgICAgPHN0b3Agb2Zmc2V0PSIxIiBzdG9wLWNvbG9yPSIjRTBCNDVDIiBzdG9wLW9wYWNpdHk9"
    "IjAiLz4KICAgICAgICA8L3JhZGlhbEdyYWRpZW50PgogICAgICAgIDxtYXNrIGlkPSJjcmVzY2VudCI+"
    "CiAgICAgICAgICA8Y2lyY2xlIGN4PSIyNTAiIGN5PSIxOTAiIHI9IjQ2IiBmaWxsPSIjZmZmIi8+CiAg"
    "ICAgICAgICA8Y2lyY2xlIGN4PSIyNzIiIGN5PSIxNzgiIHI9IjQ0IiBmaWxsPSIjMDAwIi8+CiAgICAg"
    "ICAgPC9tYXNrPgogICAgICA8L2RlZnM+CiAgICAgIDxyZWN0IHdpZHRoPSIxNjAwIiBoZWlnaHQ9IjEw"
    "MDAiIGZpbGw9InVybCgjc2t5KSIvPgogICAgICA8Y2lyY2xlIGN4PSI1MTgiIGN5PSI4NCIgcj0iMC42"
    "IiBmaWxsPSIjRUNFNkRBIiBvcGFjaXR5PSIwLjMwIi8+PGNpcmNsZSBjeD0iODU3IiBjeT0iMjA1IiBy"
    "PSIwLjYiIGZpbGw9IiNFQ0U2REEiIG9wYWNpdHk9IjAuODQiLz48Y2lyY2xlIGN4PSIzNDQiIGN5PSI0"
    "OCIgcj0iMS40IiBmaWxsPSIjRUNFNkRBIiBvcGFjaXR5PSIwLjMwIi8+PGNpcmNsZSBjeD0iMTQ1IiBj"
    "eT0iMjM4IiByPSIwLjYiIGZpbGw9IiNFQ0U2REEiIG9wYWNpdHk9IjAuODciLz48Y2lyY2xlIGN4PSIx"
    "MDA5IiBjeT0iMzI2IiByPSIwLjYiIGZpbGw9IiNFQ0U2REEiIG9wYWNpdHk9IjAuNjMiLz48Y2lyY2xl"
    "IGN4PSI2MzUiIGN5PSI1NDciIHI9IjAuNiIgZmlsbD0iI0VDRTZEQSIgb3BhY2l0eT0iMC42MSIvPjxj"
    "aXJjbGUgY3g9IjIxMyIgY3k9IjIzNSIgcj0iMC42IiBmaWxsPSIjRUNFNkRBIiBvcGFjaXR5PSIwLjYy"
    "Ii8+PGNpcmNsZSBjeD0iODk2IiBjeT0iMzgyIiByPSIwLjYiIGZpbGw9IiNFQ0U2REEiIG9wYWNpdHk9"
    "IjAuNjMiLz48Y2lyY2xlIGN4PSIxMDIyIiBjeT0iMjA5IiByPSIwLjYiIGZpbGw9IiNFQ0U2REEiIG9w"
    "YWNpdHk9IjAuNjIiLz48Y2lyY2xlIGN4PSI5OTAiIGN5PSIyNzgiIHI9IjEuNCIgZmlsbD0iI0VDRTZE"
    "QSIgb3BhY2l0eT0iMC43NiIvPjxjaXJjbGUgY3g9Ijc0NSIgY3k9IjUxNyIgcj0iMS4wIiBmaWxsPSIj"
    "RUNFNkRBIiBvcGFjaXR5PSIwLjQ0Ii8+PGNpcmNsZSBjeD0iMTI3MSIgY3k9IjM5MSIgcj0iMC44IiBm"
    "aWxsPSIjRUNFNkRBIiBvcGFjaXR5PSIwLjMwIi8+PGNpcmNsZSBjeD0iNDgwIiBjeT0iMjc3IiByPSIx"
    "LjAiIGZpbGw9IiNFQ0U2REEiIG9wYWNpdHk9IjAuNzIiLz48Y2lyY2xlIGN4PSI0NjEiIGN5PSI1NDki"
    "IHI9IjAuNiIgZmlsbD0iI0VDRTZEQSIgb3BhY2l0eT0iMC41OCIvPjxjaXJjbGUgY3g9IjI2NCIgY3k9"
    "IjE5MiIgcj0iMS40IiBmaWxsPSIjRUNFNkRBIiBvcGFjaXR5PSIwLjUyIi8+PGNpcmNsZSBjeD0iMTUz"
    "OSIgY3k9IjQzIiByPSIxLjAiIGZpbGw9IiNFQ0U2REEiIG9wYWNpdHk9IjAuNDciLz48Y2lyY2xlIGN4"
    "PSI1NjAiIGN5PSIyNzgiIHI9IjEuNCIgZmlsbD0iI0VDRTZEQSIgb3BhY2l0eT0iMC4yOSIvPjxjaXJj"
    "bGUgY3g9IjE1MCIgY3k9IjE1MSIgcj0iMC42IiBmaWxsPSIjRUNFNkRBIiBvcGFjaXR5PSIwLjI5Ii8+"
    "PGNpcmNsZSBjeD0iMTEyMiIgY3k9IjM2MiIgcj0iMS40IiBmaWxsPSIjRUNFNkRBIiBvcGFjaXR5PSIw"
    "LjQzIi8+PGNpcmNsZSBjeD0iNjE3IiBjeT0iMzc0IiByPSIwLjYiIGZpbGw9IiNFQ0U2REEiIG9wYWNp"
    "dHk9IjAuODYiLz48Y2lyY2xlIGN4PSI1NjkiIGN5PSIzNDIiIHI9IjEuNCIgZmlsbD0iI0VDRTZEQSIg"
    "b3BhY2l0eT0iMC4yOSIvPjxjaXJjbGUgY3g9IjEyMjkiIGN5PSI3MiIgcj0iMC44IiBmaWxsPSIjRUNF"
    "NkRBIiBvcGFjaXR5PSIwLjUxIi8+PGNpcmNsZSBjeD0iMTQ2NyIgY3k9IjI3OCIgcj0iMC44IiBmaWxs"
    "PSIjRUNFNkRBIiBvcGFjaXR5PSIwLjU0Ii8+PGNpcmNsZSBjeD0iODc5IiBjeT0iNDk1IiByPSIxLjQi"
    "IGZpbGw9IiNFQ0U2REEiIG9wYWNpdHk9IjAuODEiLz48Y2lyY2xlIGN4PSI0NDUiIGN5PSIyMzMiIHI9"
    "IjEuMCIgZmlsbD0iI0VDRTZEQSIgb3BhY2l0eT0iMC42OSIvPjxjaXJjbGUgY3g9IjYwOSIgY3k9IjEy"
    "OSIgcj0iMC42IiBmaWxsPSIjRUNFNkRBIiBvcGFjaXR5PSIwLjM2Ii8+PGNpcmNsZSBjeD0iMzcxIiBj"
    "eT0iMTMxIiByPSIxLjQiIGZpbGw9IiNFQ0U2REEiIG9wYWNpdHk9IjAuNzkiLz48Y2lyY2xlIGN4PSIy"
    "OTIiIGN5PSIxNTgiIHI9IjAuOCIgZmlsbD0iI0VDRTZEQSIgb3BhY2l0eT0iMC41MiIvPjxjaXJjbGUg"
    "Y3g9IjU5MSIgY3k9IjMxNyIgcj0iMC44IiBmaWxsPSIjRUNFNkRBIiBvcGFjaXR5PSIwLjcwIi8+PGNp"
    "cmNsZSBjeD0iODI1IiBjeT0iMzQ2IiByPSIwLjYiIGZpbGw9IiNFQ0U2REEiIG9wYWNpdHk9IjAuNTUi"
    "Lz48Y2lyY2xlIGN4PSIxMzk0IiBjeT0iNTMzIiByPSIxLjQiIGZpbGw9IiNFQ0U2REEiIG9wYWNpdHk9"
    "IjAuNTEiLz48Y2lyY2xlIGN4PSI2MzEiIGN5PSIyNzAiIHI9IjEuNCIgZmlsbD0iI0VDRTZEQSIgb3Bh"
    "Y2l0eT0iMC4yOSIvPjxjaXJjbGUgY3g9IjEwOCIgY3k9IjExNyIgcj0iMC44IiBmaWxsPSIjRUNFNkRB"
    "IiBvcGFjaXR5PSIwLjMyIi8+PGNpcmNsZSBjeD0iOTYxIiBjeT0iNTciIHI9IjAuOCIgZmlsbD0iI0VD"
    "RTZEQSIgb3BhY2l0eT0iMC42MCIvPjxjaXJjbGUgY3g9IjE1MTgiIGN5PSIzNDQiIHI9IjAuNiIgZmls"
    "bD0iI0VDRTZEQSIgb3BhY2l0eT0iMC44MiIvPjxjaXJjbGUgY3g9Ijk4MyIgY3k9IjgzIiByPSIxLjAi"
    "IGZpbGw9IiNFQ0U2REEiIG9wYWNpdHk9IjAuODciLz48Y2lyY2xlIGN4PSI5NjQiIGN5PSIyNjYiIHI9"
    "IjAuNiIgZmlsbD0iI0VDRTZEQSIgb3BhY2l0eT0iMC44MCIvPjxjaXJjbGUgY3g9IjE1ODkiIGN5PSIy"
    "NjEiIHI9IjEuNCIgZmlsbD0iI0VDRTZEQSIgb3BhY2l0eT0iMC40NSIvPjxjaXJjbGUgY3g9IjIzMSIg"
    "Y3k9IjQyMCIgcj0iMS4wIiBmaWxsPSIjRUNFNkRBIiBvcGFjaXR5PSIwLjU2Ii8+PGNpcmNsZSBjeD0i"
    "MTEwNyIgY3k9IjI4OSIgcj0iMC44IiBmaWxsPSIjRUNFNkRBIiBvcGFjaXR5PSIwLjg3Ii8+PGNpcmNs"
    "ZSBjeD0iODQ1IiBjeT0iODIiIHI9IjAuNiIgZmlsbD0iI0VDRTZEQSIgb3BhY2l0eT0iMC43NCIvPjxj"
    "aXJjbGUgY3g9IjQ3NyIgY3k9IjM2MCIgcj0iMC42IiBmaWxsPSIjRUNFNkRBIiBvcGFjaXR5PSIwLjcw"
    "Ii8+PGNpcmNsZSBjeD0iNDE4IiBjeT0iMjA1IiByPSIwLjgiIGZpbGw9IiNFQ0U2REEiIG9wYWNpdHk9"
    "IjAuNDgiLz48Y2lyY2xlIGN4PSIzNTYiIGN5PSIzMDMiIHI9IjEuMCIgZmlsbD0iI0VDRTZEQSIgb3Bh"
    "Y2l0eT0iMC42NiIvPjxjaXJjbGUgY3g9Ijk4MSIgY3k9IjQ0MiIgcj0iMC44IiBmaWxsPSIjRUNFNkRB"
    "IiBvcGFjaXR5PSIwLjc3Ii8+PGNpcmNsZSBjeD0iMTMwOSIgY3k9IjQxNCIgcj0iMC44IiBmaWxsPSIj"
    "RUNFNkRBIiBvcGFjaXR5PSIwLjM4Ii8+PGNpcmNsZSBjeD0iNzg4IiBjeT0iNDA5IiByPSIwLjYiIGZp"
    "bGw9IiNFQ0U2REEiIG9wYWNpdHk9IjAuNzYiLz48Y2lyY2xlIGN4PSI3NTYiIGN5PSIxMDgiIHI9IjEu"
    "MCIgZmlsbD0iI0VDRTZEQSIgb3BhY2l0eT0iMC41NCIvPjxjaXJjbGUgY3g9IjE0OTkiIGN5PSI1NTMi"
    "IHI9IjEuMCIgZmlsbD0iI0VDRTZEQSIgb3BhY2l0eT0iMC4zMCIvPjxjaXJjbGUgY3g9IjE2MyIgY3k9"
    "IjI2MyIgcj0iMS4wIiBmaWxsPSIjRUNFNkRBIiBvcGFjaXR5PSIwLjM4Ii8+PGNpcmNsZSBjeD0iOTk5"
    "IiBjeT0iNTA0IiByPSIwLjYiIGZpbGw9IiNFQ0U2REEiIG9wYWNpdHk9IjAuNTYiLz48Y2lyY2xlIGN4"
    "PSIxMDQ1IiBjeT0iNDQ4IiByPSIwLjYiIGZpbGw9IiNFQ0U2REEiIG9wYWNpdHk9IjAuNzkiLz48Y2ly"
    "Y2xlIGN4PSIxOTIiIGN5PSIyMTgiIHI9IjAuOCIgZmlsbD0iI0VDRTZEQSIgb3BhY2l0eT0iMC41NiIv"
    "PjxjaXJjbGUgY3g9IjI4NiIgY3k9IjQ0MiIgcj0iMS4wIiBmaWxsPSIjRUNFNkRBIiBvcGFjaXR5PSIw"
    "LjMxIi8+PGNpcmNsZSBjeD0iMTUxNCIgY3k9IjQwNCIgcj0iMS40IiBmaWxsPSIjRUNFNkRBIiBvcGFj"
    "aXR5PSIwLjUxIi8+PGNpcmNsZSBjeD0iMTUxNSIgY3k9IjQwNiIgcj0iMC44IiBmaWxsPSIjRUNFNkRB"
    "IiBvcGFjaXR5PSIwLjkwIi8+PGNpcmNsZSBjeD0iNDQiIGN5PSIzMzEiIHI9IjEuNCIgZmlsbD0iI0VD"
    "RTZEQSIgb3BhY2l0eT0iMC43NyIvPjxjaXJjbGUgY3g9IjIzNCIgY3k9IjQ2MyIgcj0iMS40IiBmaWxs"
    "PSIjRUNFNkRBIiBvcGFjaXR5PSIwLjY4Ii8+PGNpcmNsZSBjeD0iNTYxIiBjeT0iMzA3IiByPSIwLjgi"
    "IGZpbGw9IiNFQ0U2REEiIG9wYWNpdHk9IjAuMjYiLz48Y2lyY2xlIGN4PSIxMjc5IiBjeT0iNDA3IiBy"
    "PSIwLjYiIGZpbGw9IiNFQ0U2REEiIG9wYWNpdHk9IjAuNTkiLz48Y2lyY2xlIGN4PSIxNDk0IiBjeT0i"
    "MjQzIiByPSIwLjgiIGZpbGw9IiNFQ0U2REEiIG9wYWNpdHk9IjAuNzkiLz48Y2lyY2xlIGN4PSIzMzgi"
    "IGN5PSIxNDEiIHI9IjEuMCIgZmlsbD0iI0VDRTZEQSIgb3BhY2l0eT0iMC41OCIvPjxjaXJjbGUgY3g9"
    "IjEyMjIiIGN5PSIxODMiIHI9IjEuNCIgZmlsbD0iI0VDRTZEQSIgb3BhY2l0eT0iMC43OSIvPjxjaXJj"
    "bGUgY3g9Ijk3IiBjeT0iNDE0IiByPSIxLjQiIGZpbGw9IiNFQ0U2REEiIG9wYWNpdHk9IjAuNjgiLz48"
    "Y2lyY2xlIGN4PSIxMzA0IiBjeT0iMjg5IiByPSIwLjgiIGZpbGw9IiNFQ0U2REEiIG9wYWNpdHk9IjAu"
    "NjAiLz48Y2lyY2xlIGN4PSI4MzgiIGN5PSIxMCIgcj0iMS40IiBmaWxsPSIjRUNFNkRBIiBvcGFjaXR5"
    "PSIwLjc1Ii8+PGNpcmNsZSBjeD0iOTc0IiBjeT0iNDM1IiByPSIwLjgiIGZpbGw9IiNFQ0U2REEiIG9w"
    "YWNpdHk9IjAuMzYiLz48Y2lyY2xlIGN4PSI3NTgiIGN5PSI0MDYiIHI9IjAuNiIgZmlsbD0iI0VDRTZE"
    "QSIgb3BhY2l0eT0iMC40NiIvPjxjaXJjbGUgY3g9IjgyOSIgY3k9IjMxMSIgcj0iMC42IiBmaWxsPSIj"
    "RUNFNkRBIiBvcGFjaXR5PSIwLjgyIi8+PGNpcmNsZSBjeD0iOTEiIGN5PSIxMDciIHI9IjAuNiIgZmls"
    "bD0iI0VDRTZEQSIgb3BhY2l0eT0iMC43NSIvPjxjaXJjbGUgY3g9IjgxMiIgY3k9IjMxNSIgcj0iMC42"
    "IiBmaWxsPSIjRUNFNkRBIiBvcGFjaXR5PSIwLjU0Ii8+PGNpcmNsZSBjeD0iOTgwIiBjeT0iMjgzIiBy"
    "PSIwLjgiIGZpbGw9IiNFQ0U2REEiIG9wYWNpdHk9IjAuNzAiLz48Y2lyY2xlIGN4PSI3MjQiIGN5PSIy"
    "OTkiIHI9IjEuNCIgZmlsbD0iI0VDRTZEQSIgb3BhY2l0eT0iMC41OCIvPjxjaXJjbGUgY3g9IjM5NiIg"
    "Y3k9IjI5MyIgcj0iMS4wIiBmaWxsPSIjRUNFNkRBIiBvcGFjaXR5PSIwLjg1Ii8+PGNpcmNsZSBjeD0i"
    "MTQyOCIgY3k9IjExMyIgcj0iMS40IiBmaWxsPSIjRUNFNkRBIiBvcGFjaXR5PSIwLjM0Ii8+PGNpcmNs"
    "ZSBjeD0iMTk1IiBjeT0iMjQ4IiByPSIwLjYiIGZpbGw9IiNFQ0U2REEiIG9wYWNpdHk9IjAuNjkiLz48"
    "Y2lyY2xlIGN4PSI2ODUiIGN5PSIxMTkiIHI9IjEuMCIgZmlsbD0iI0VDRTZEQSIgb3BhY2l0eT0iMC43"
    "NiIvPjxjaXJjbGUgY3g9IjE0MzUiIGN5PSI4NiIgcj0iMS4wIiBmaWxsPSIjRUNFNkRBIiBvcGFjaXR5"
    "PSIwLjM0Ii8+PGNpcmNsZSBjeD0iMTQxMyIgY3k9IjU0MiIgcj0iMC44IiBmaWxsPSIjRUNFNkRBIiBv"
    "cGFjaXR5PSIwLjc0Ii8+PGNpcmNsZSBjeD0iMTUxIiBjeT0iNDk2IiByPSIwLjgiIGZpbGw9IiNFQ0U2"
    "REEiIG9wYWNpdHk9IjAuODkiLz48Y2lyY2xlIGN4PSIxMzMyIiBjeT0iOTAiIHI9IjEuNCIgZmlsbD0i"
    "I0VDRTZEQSIgb3BhY2l0eT0iMC45MCIvPjxjaXJjbGUgY3g9IjY0NiIgY3k9IjIzNiIgcj0iMS4wIiBm"
    "aWxsPSIjRUNFNkRBIiBvcGFjaXR5PSIwLjQ2Ii8+PGNpcmNsZSBjeD0iMTE1NSIgY3k9IjExIiByPSIx"
    "LjQiIGZpbGw9IiNFQ0U2REEiIG9wYWNpdHk9IjAuNTQiLz48Y2lyY2xlIGN4PSIyOSIgY3k9IjE4NiIg"
    "cj0iMS4wIiBmaWxsPSIjRUNFNkRBIiBvcGFjaXR5PSIwLjU4Ii8+PGNpcmNsZSBjeD0iMTAzIiBjeT0i"
    "NTUyIiByPSIwLjgiIGZpbGw9IiNFQ0U2REEiIG9wYWNpdHk9IjAuODgiLz48Y2lyY2xlIGN4PSIxNjgi"
    "IGN5PSIxNDkiIHI9IjAuNiIgZmlsbD0iI0VDRTZEQSIgb3BhY2l0eT0iMC44NCIvPjxjaXJjbGUgY3g9"
    "IjI5MCIgY3k9IjQyMyIgcj0iMS40IiBmaWxsPSIjRUNFNkRBIiBvcGFjaXR5PSIwLjgwIi8+PGNpcmNs"
    "ZSBjeD0iMTA4MiIgY3k9IjUzMCIgcj0iMS40IiBmaWxsPSIjRUNFNkRBIiBvcGFjaXR5PSIwLjM1Ii8+"
    "PGNpcmNsZSBjeD0iMTQ3MSIgY3k9IjMyMCIgcj0iMS4wIiBmaWxsPSIjRUNFNkRBIiBvcGFjaXR5PSIw"
    "LjMxIi8+PGNpcmNsZSBjeD0iOTIiIGN5PSIzODUiIHI9IjEuNCIgZmlsbD0iI0VDRTZEQSIgb3BhY2l0"
    "eT0iMC44MyIvPjxjaXJjbGUgY3g9IjQzMCIgY3k9IjkiIHI9IjAuNiIgZmlsbD0iI0VDRTZEQSIgb3Bh"
    "Y2l0eT0iMC43NyIvPjxjaXJjbGUgY3g9IjEzNCIgY3k9IjQ3OSIgcj0iMC42IiBmaWxsPSIjRUNFNkRB"
    "IiBvcGFjaXR5PSIwLjQyIi8+PGNpcmNsZSBjeD0iMTk1IiBjeT0iNiIgcj0iMS40IiBmaWxsPSIjRUNF"
    "NkRBIiBvcGFjaXR5PSIwLjg1Ii8+PGNpcmNsZSBjeD0iNDI5IiBjeT0iNzIiIHI9IjAuOCIgZmlsbD0i"
    "I0VDRTZEQSIgb3BhY2l0eT0iMC44NiIvPjxjaXJjbGUgY3g9IjE1NTEiIGN5PSIxNDciIHI9IjAuOCIg"
    "ZmlsbD0iI0VDRTZEQSIgb3BhY2l0eT0iMC4zOCIvPjxjaXJjbGUgY3g9IjQ5OSIgY3k9IjE3MSIgcj0i"
    "MC44IiBmaWxsPSIjRUNFNkRBIiBvcGFjaXR5PSIwLjQ0Ii8+PGNpcmNsZSBjeD0iODAwIiBjeT0iMTAw"
    "IiByPSIxLjAiIGZpbGw9IiNFQ0U2REEiIG9wYWNpdHk9IjAuNzciLz48Y2lyY2xlIGN4PSIxNTkxIiBj"
    "eT0iMjEiIHI9IjAuNiIgZmlsbD0iI0VDRTZEQSIgb3BhY2l0eT0iMC43MyIvPjxjaXJjbGUgY3g9Ijg4"
    "MiIgY3k9IjEwNiIgcj0iMS40IiBmaWxsPSIjRUNFNkRBIiBvcGFjaXR5PSIwLjQxIi8+PGNpcmNsZSBj"
    "eD0iNzE1IiBjeT0iMzY5IiByPSIxLjQiIGZpbGw9IiNFQ0U2REEiIG9wYWNpdHk9IjAuNjgiLz48Y2ly"
    "Y2xlIGN4PSI4NzMiIGN5PSI0OTgiIHI9IjEuMCIgZmlsbD0iI0VDRTZEQSIgb3BhY2l0eT0iMC43MCIv"
    "PjxjaXJjbGUgY3g9IjE1NzIiIGN5PSIxOTIiIHI9IjAuOCIgZmlsbD0iI0VDRTZEQSIgb3BhY2l0eT0i"
    "MC41MSIvPjxjaXJjbGUgY3g9IjU1NiIgY3k9IjMwIiByPSIwLjgiIGZpbGw9IiNFQ0U2REEiIG9wYWNp"
    "dHk9IjAuMjYiLz48Y2lyY2xlIGN4PSIxMDAxIiBjeT0iNDkzIiByPSIxLjQiIGZpbGw9IiNFQ0U2REEi"
    "IG9wYWNpdHk9IjAuMzYiLz48Y2lyY2xlIGN4PSIxMzUiIGN5PSI0NzEiIHI9IjEuMCIgZmlsbD0iI0VD"
    "RTZEQSIgb3BhY2l0eT0iMC42NCIvPjxjaXJjbGUgY3g9IjExMDgiIGN5PSIyNSIgcj0iMC44IiBmaWxs"
    "PSIjRUNFNkRBIiBvcGFjaXR5PSIwLjM1Ii8+PGNpcmNsZSBjeD0iNzEzIiBjeT0iMTQ3IiByPSIxLjAi"
    "IGZpbGw9IiNFQ0U2REEiIG9wYWNpdHk9IjAuODgiLz48Y2lyY2xlIGN4PSI4NzUiIGN5PSIxMzciIHI9"
    "IjEuMCIgZmlsbD0iI0VDRTZEQSIgb3BhY2l0eT0iMC4zOSIvPjxjaXJjbGUgY3g9IjI5MyIgY3k9IjE4"
    "OCIgcj0iMC42IiBmaWxsPSIjRUNFNkRBIiBvcGFjaXR5PSIwLjU2Ii8+PGNpcmNsZSBjeD0iODA0IiBj"
    "eT0iMTEzIiByPSIwLjYiIGZpbGw9IiNFQ0U2REEiIG9wYWNpdHk9IjAuMzEiLz48Y2lyY2xlIGN4PSIx"
    "MzA3IiBjeT0iODEiIHI9IjAuNiIgZmlsbD0iI0VDRTZEQSIgb3BhY2l0eT0iMC41MSIvPjxjaXJjbGUg"
    "Y3g9IjQ3OSIgY3k9IjM1MyIgcj0iMC42IiBmaWxsPSIjRUNFNkRBIiBvcGFjaXR5PSIwLjYzIi8+PGNp"
    "cmNsZSBjeD0iODQ3IiBjeT0iNDIwIiByPSIxLjQiIGZpbGw9IiNFQ0U2REEiIG9wYWNpdHk9IjAuNzUi"
    "Lz48Y2lyY2xlIGN4PSIxMTUzIiBjeT0iMjc3IiByPSIxLjAiIGZpbGw9IiNFQ0U2REEiIG9wYWNpdHk9"
    "IjAuNzIiLz48Y2lyY2xlIGN4PSIxMDI5IiBjeT0iMjUiIHI9IjEuNCIgZmlsbD0iI0VDRTZEQSIgb3Bh"
    "Y2l0eT0iMC43MyIvPjxjaXJjbGUgY3g9IjEzMDAiIGN5PSI3OCIgcj0iMC42IiBmaWxsPSIjRUNFNkRB"
    "IiBvcGFjaXR5PSIwLjc5Ii8+PGNpcmNsZSBjeD0iOTM0IiBjeT0iNTAwIiByPSIwLjgiIGZpbGw9IiNF"
    "Q0U2REEiIG9wYWNpdHk9IjAuMzEiLz48Y2lyY2xlIGN4PSI2NyIgY3k9IjM1NyIgcj0iMC42IiBmaWxs"
    "PSIjRUNFNkRBIiBvcGFjaXR5PSIwLjQ5Ii8+PGNpcmNsZSBjeD0iNzIyIiBjeT0iMjgiIHI9IjAuNiIg"
    "ZmlsbD0iI0VDRTZEQSIgb3BhY2l0eT0iMC42NiIvPjxjaXJjbGUgY3g9IjEwODkiIGN5PSIyNzQiIHI9"
    "IjAuNiIgZmlsbD0iI0VDRTZEQSIgb3BhY2l0eT0iMC41NSIvPjxjaXJjbGUgY3g9IjExMiIgY3k9IjUy"
    "MiIgcj0iMC42IiBmaWxsPSIjRUNFNkRBIiBvcGFjaXR5PSIwLjY4Ii8+PGNpcmNsZSBjeD0iMTA2IiBj"
    "eT0iNDEzIiByPSIxLjAiIGZpbGw9IiNFQ0U2REEiIG9wYWNpdHk9IjAuNzgiLz48Y2lyY2xlIGN4PSIx"
    "MzU0IiBjeT0iMTMxIiByPSIwLjgiIGZpbGw9IiNFQ0U2REEiIG9wYWNpdHk9IjAuNDAiLz48Y2lyY2xl"
    "IGN4PSIxMDQwIiBjeT0iMjU4IiByPSIxLjQiIGZpbGw9IiNFQ0U2REEiIG9wYWNpdHk9IjAuMzAiLz48"
    "Y2lyY2xlIGN4PSIxNDU3IiBjeT0iMTYxIiByPSIwLjYiIGZpbGw9IiNFQ0U2REEiIG9wYWNpdHk9IjAu"
    "NjUiLz48Y2lyY2xlIGN4PSIxMDI4IiBjeT0iNDMiIHI9IjAuOCIgZmlsbD0iI0VDRTZEQSIgb3BhY2l0"
    "eT0iMC40NyIvPjxjaXJjbGUgY3g9IjEwNDIiIGN5PSIzODgiIHI9IjAuOCIgZmlsbD0iI0VDRTZEQSIg"
    "b3BhY2l0eT0iMC4yNiIvPjxjaXJjbGUgY3g9Ijk3IiBjeT0iMTUxIiByPSIwLjYiIGZpbGw9IiNFQ0U2"
    "REEiIG9wYWNpdHk9IjAuNzAiLz48Y2lyY2xlIGN4PSIxMDgxIiBjeT0iMTYzIiByPSIxLjAiIGZpbGw9"
    "IiNFQ0U2REEiIG9wYWNpdHk9IjAuNTUiLz48Y2lyY2xlIGN4PSI3NDYiIGN5PSI2NiIgcj0iMC44IiBm"
    "aWxsPSIjRUNFNkRBIiBvcGFjaXR5PSIwLjQ1Ii8+PGNpcmNsZSBjeD0iMTM3IiBjeT0iMjY1IiByPSIx"
    "LjAiIGZpbGw9IiNFQ0U2REEiIG9wYWNpdHk9IjAuNTUiLz48Y2lyY2xlIGN4PSIxMzEyIiBjeT0iNTQy"
    "IiByPSIxLjQiIGZpbGw9IiNFQ0U2REEiIG9wYWNpdHk9IjAuOTAiLz48Y2lyY2xlIGN4PSI2MTkiIGN5"
    "PSI1MTMiIHI9IjAuOCIgZmlsbD0iI0VDRTZEQSIgb3BhY2l0eT0iMC4zMCIvPjxjaXJjbGUgY3g9IjE0"
    "NCIgY3k9IjQxOSIgcj0iMS4wIiBmaWxsPSIjRUNFNkRBIiBvcGFjaXR5PSIwLjg3Ii8+PGNpcmNsZSBj"
    "eD0iMjEyIiBjeT0iNDU5IiByPSIxLjAiIGZpbGw9IiNFQ0U2REEiIG9wYWNpdHk9IjAuODMiLz48Y2ly"
    "Y2xlIGN4PSIxMTI1IiBjeT0iMTMwIiByPSIxLjQiIGZpbGw9IiNFQ0U2REEiIG9wYWNpdHk9IjAuNTEi"
    "Lz48Y2lyY2xlIGN4PSIyNTUiIGN5PSI1MzIiIHI9IjEuNCIgZmlsbD0iI0VDRTZEQSIgb3BhY2l0eT0i"
    "MC41MSIvPjxjaXJjbGUgY3g9IjExNjMiIGN5PSIyMzMiIHI9IjEuNCIgZmlsbD0iI0VDRTZEQSIgb3Bh"
    "Y2l0eT0iMC40NiIvPjxjaXJjbGUgY3g9IjEzNDQiIGN5PSIxIiByPSIxLjAiIGZpbGw9IiNFQ0U2REEi"
    "IG9wYWNpdHk9IjAuODAiLz48Y2lyY2xlIGN4PSIxOTIiIGN5PSI1MTkiIHI9IjAuNiIgZmlsbD0iI0VD"
    "RTZEQSIgb3BhY2l0eT0iMC44NCIvPgogICAgICA8Y2lyY2xlIGN4PSIyNTAiIGN5PSIxOTAiIHI9IjE0"
    "MCIgZmlsbD0idXJsKCNnbG93KSIvPgogICAgICA8Y2lyY2xlIGN4PSIyNTAiIGN5PSIxOTAiIHI9IjQ2"
    "IiBmaWxsPSIjRTBCNDVDIiBtYXNrPSJ1cmwoI2NyZXNjZW50KSIgb3BhY2l0eT0iLjkiLz4KICAgICAg"
    "PHBhdGggZD0iTTAgODYwIEMgMzAwIDgwMCwgNTIwIDgzMCwgNzYwIDgwMCBTIDEyMDAgNjkwLCAxNjAw"
    "IDc2MCBMMTYwMCAxMDAwIEwwIDEwMDAgWiIKICAgICAgICAgICAgZmlsbD0iIzFBMjQ0NCIvPgogICAg"
    "ICA8cGF0aCBkPSJNOTYwIDgwMCBDIDEwNDAgNzYwLCAxMTAwIDc0MiwgMTE0MCA3NDIgTDE0ODAgNzQy"
    "IEMgMTUzMCA3NDYsIDE1NzAgNzYwLCAxNjAwIDc3MAogICAgICAgICAgICAgICBMMTYwMCAxMDAwIEw4"
    "NjAgMTAwMCBaIiBmaWxsPSIjMTExQTMzIi8+CiAgICAgIAogICAgICA8cmVjdCB4PSIxMTk4IiB5PSI3"
    "NDIiIHdpZHRoPSIyNzQiIGhlaWdodD0iOCIgZmlsbD0iIzBDMTMyNiIvPgogICAgICA8cmVjdCB4PSIx"
    "MjA0IiB5PSI3MzYiIHdpZHRoPSIyNjIiIGhlaWdodD0iOCIgZmlsbD0iIzBDMTMyNiIvPgogICAgICA8"
    "cmVjdCB4PSIxMjI0LjAiIHk9IjY1MCIgd2lkdGg9IjEwIiBoZWlnaHQ9IjkyIiBmaWxsPSIjMEMxMzI2"
    "Ii8+PHJlY3QgeD0iMTI1NC4zIiB5PSI2NTAiIHdpZHRoPSIxMCIgaGVpZ2h0PSI5MiIgZmlsbD0iIzBD"
    "MTMyNiIvPjxyZWN0IHg9IjEyODQuNiIgeT0iNjUwIiB3aWR0aD0iMTAiIGhlaWdodD0iOTIiIGZpbGw9"
    "IiMwQzEzMjYiLz48cmVjdCB4PSIxMzE0LjkiIHk9IjY1MCIgd2lkdGg9IjEwIiBoZWlnaHQ9IjkyIiBm"
    "aWxsPSIjMEMxMzI2Ii8+PHJlY3QgeD0iMTM0NS4xIiB5PSI2NTAiIHdpZHRoPSIxMCIgaGVpZ2h0PSI5"
    "MiIgZmlsbD0iIzBDMTMyNiIvPjxyZWN0IHg9IjEzNzUuNCIgeT0iNjUwIiB3aWR0aD0iMTAiIGhlaWdo"
    "dD0iOTIiIGZpbGw9IiMwQzEzMjYiLz48cmVjdCB4PSIxNDA1LjciIHk9IjY1MCIgd2lkdGg9IjEwIiBo"
    "ZWlnaHQ9IjkyIiBmaWxsPSIjMEMxMzI2Ii8+PHJlY3QgeD0iMTQzNi4wIiB5PSI2NTAiIHdpZHRoPSIx"
    "MCIgaGVpZ2h0PSI5MiIgZmlsbD0iIzBDMTMyNiIvPgogICAgICA8cmVjdCB4PSIxMjEwIiB5PSI2MzIi"
    "IHdpZHRoPSIyNTAiIGhlaWdodD0iMjAiIGZpbGw9IiMwQzEzMjYiLz4KICAgICAgPHBvbHlnb24gcG9p"
    "bnRzPSIxMjA0LDYzMiAxMzM1LjAsNTkyIDE0NjYsNjMyIgogICAgICAgICAgICAgICBmaWxsPSIjMEMx"
    "MzI2Ii8+CiAgICAgIDxyZWN0IHg9IjEyMTAiIHk9IjYzMCIgd2lkdGg9IjI1MCIgaGVpZ2h0PSIyIiBm"
    "aWxsPSIjRTBCNDVDIiBvcGFjaXR5PSIuMzUiLz4KICAgIAogICAgICA8cGF0aCBkPSJNMCA5MjAgQyA0"
    "MDAgODgwLCA4MDAgOTMwLCAxNjAwIDg5MCBMMTYwMCAxMDAwIEwwIDEwMDAgWiIgZmlsbD0iIzBBMTAy"
    "MiIvPgogICAgICA8cGF0aCBkPSJNLTIwIDcwMCBDIDkwIDY0MCwgMTcwIDYwMCwgMzAwIDU2MCIgc3Ry"
    "b2tlPSIjMEExMDIyIiBzdHJva2Utd2lkdGg9IjUiIGZpbGw9Im5vbmUiLz48ZWxsaXBzZSBjeD0iMCIg"
    "Y3k9IjAiIHJ4PSIyNiIgcnk9IjgiIGZpbGw9IiMwQTEwMjIiIHRyYW5zZm9ybT0idHJhbnNsYXRlKDQw"
    "IDY3MCkgcm90YXRlKC00MCkiLz48ZWxsaXBzZSBjeD0iMCIgY3k9IjAiIHJ4PSIyNiIgcnk9IjgiIGZp"
    "bGw9IiMwQTEwMjIiIHRyYW5zZm9ybT0idHJhbnNsYXRlKDcwIDY0MCkgcm90YXRlKDIwKSIvPjxlbGxp"
    "cHNlIGN4PSIwIiBjeT0iMCIgcng9IjI2IiByeT0iOCIgZmlsbD0iIzBBMTAyMiIgdHJhbnNmb3JtPSJ0"
    "cmFuc2xhdGUoMTEwIDY0MCkgcm90YXRlKC0zMCkiLz48ZWxsaXBzZSBjeD0iMCIgY3k9IjAiIHJ4PSIy"
    "NiIgcnk9IjgiIGZpbGw9IiMwQTEwMjIiIHRyYW5zZm9ybT0idHJhbnNsYXRlKDE0MCA2MTIpIHJvdGF0"
    "ZSgyNSkiLz48ZWxsaXBzZSBjeD0iMCIgY3k9IjAiIHJ4PSIyNiIgcnk9IjgiIGZpbGw9IiMwQTEwMjIi"
    "IHRyYW5zZm9ybT0idHJhbnNsYXRlKDE4MCA2MTApIHJvdGF0ZSgtMjUpIi8+PGVsbGlwc2UgY3g9IjAi"
    "IGN5PSIwIiByeD0iMjYiIHJ5PSI4IiBmaWxsPSIjMEExMDIyIiB0cmFuc2Zvcm09InRyYW5zbGF0ZSgy"
    "MTAgNTg1KSByb3RhdGUoMzApIi8+PGVsbGlwc2UgY3g9IjAiIGN5PSIwIiByeD0iMjYiIHJ5PSI4IiBm"
    "aWxsPSIjMEExMDIyIiB0cmFuc2Zvcm09InRyYW5zbGF0ZSgyNTAgNTgyKSByb3RhdGUoLTIwKSIvPjxl"
    "bGxpcHNlIGN4PSIwIiBjeT0iMCIgcng9IjI2IiByeT0iOCIgZmlsbD0iIzBBMTAyMiIgdHJhbnNmb3Jt"
    "PSJ0cmFuc2xhdGUoMjgyIDU2Mikgcm90YXRlKDE1KSIvPgogICAgICA8cGF0aCBkPSJNMTY0MCAyNjAg"
    "QyAxNTQwIDMwMCwgMTQ3MCAzNDAsIDEzOTAgNDEwIiBzdHJva2U9IiMwQTEwMjIiIHN0cm9rZS13aWR0"
    "aD0iNCIgZmlsbD0ibm9uZSIvPjxlbGxpcHNlIGN4PSIwIiBjeT0iMCIgcng9IjIyLjA5OTk5OTk5OTk5"
    "OTk5OCIgcnk9IjYuOCIgZmlsbD0iIzBBMTAyMiIgdHJhbnNmb3JtPSJ0cmFuc2xhdGUoMTYwMCAyNzAp"
    "IHJvdGF0ZSgzMCkiLz48ZWxsaXBzZSBjeD0iMCIgY3k9IjAiIHJ4PSIyMi4wOTk5OTk5OTk5OTk5OTgi"
    "IHJ5PSI2LjgiIGZpbGw9IiMwQTEwMjIiIHRyYW5zZm9ybT0idHJhbnNsYXRlKDE1NzAgMzAwKSByb3Rh"
    "dGUoLTI1KSIvPjxlbGxpcHNlIGN4PSIwIiBjeT0iMCIgcng9IjIyLjA5OTk5OTk5OTk5OTk5OCIgcnk9"
    "IjYuOCIgZmlsbD0iIzBBMTAyMiIgdHJhbnNmb3JtPSJ0cmFuc2xhdGUoMTUzMCAzMDApIHJvdGF0ZSg0"
    "MCkiLz48ZWxsaXBzZSBjeD0iMCIgY3k9IjAiIHJ4PSIyMi4wOTk5OTk5OTk5OTk5OTgiIHJ5PSI2Ljgi"
    "IGZpbGw9IiMwQTEwMjIiIHRyYW5zZm9ybT0idHJhbnNsYXRlKDE1MDAgMzMwKSByb3RhdGUoLTIwKSIv"
    "PjxlbGxpcHNlIGN4PSIwIiBjeT0iMCIgcng9IjIyLjA5OTk5OTk5OTk5OTk5OCIgcnk9IjYuOCIgZmls"
    "bD0iIzBBMTAyMiIgdHJhbnNmb3JtPSJ0cmFuc2xhdGUoMTQ2MCAzNDApIHJvdGF0ZSgzNSkiLz48ZWxs"
    "aXBzZSBjeD0iMCIgY3k9IjAiIHJ4PSIyMi4wOTk5OTk5OTk5OTk5OTgiIHJ5PSI2LjgiIGZpbGw9IiMw"
    "QTEwMjIiIHRyYW5zZm9ybT0idHJhbnNsYXRlKDE0MzAgMzcyKSByb3RhdGUoLTMwKSIvPjxlbGxpcHNl"
    "IGN4PSIwIiBjeT0iMCIgcng9IjIyLjA5OTk5OTk5OTk5OTk5OCIgcnk9IjYuOCIgZmlsbD0iIzBBMTAy"
    "MiIgdHJhbnNmb3JtPSJ0cmFuc2xhdGUoMTQwMCAzOTgpIHJvdGF0ZSgyNSkiLz4KICAgIDwvc3ZnPg=="
    '") center bottom / cover no-repeat fixed;\n'
    "}\n"
    '[data-testid="stHeader"] { background: transparent; }\n'
    '[data-testid="stMainBlockContainer"] {\n'
    "  max-width: 780px; margin-top: 3rem; margin-bottom: 6rem;\n"
    "  padding: 2.75rem 2.5rem 2.5rem;\n"
    "  background: rgba(20, 30, 56, .78);\n"
    "  backdrop-filter: blur(6px); -webkit-backdrop-filter: blur(6px);\n"
    "  border: 1px solid rgba(224, 180, 92, .28); border-radius: 4px;\n"
    "  box-shadow: 0 30px 80px rgba(5, 8, 20, .55); position: relative;\n"
    "}\n"
    '[data-testid="stMainBlockContainer"]::before {\n'
    '  content: ""; position: absolute; left: 0; right: 0; top: 10px; height: 14px;\n'
    '  background: url("data:image/svg+xml;base64,'
    "PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHdpZHRoPSI0MCIgaGVpZ2h0PSIx"
    "NCIgdmlld0JveD0iMCAwIDQwIDE0Ij4KICAgICAgPHBhdGggZD0iTTAgMTMgSDggVjMgSDE4IFY5IEgx"
    "MyBWNiBNMjAgMTMgSDI4IFYzIEgzOCBWOSBIMzMgVjYiCiAgICAgICAgICAgIGZpbGw9Im5vbmUiIHN0"
    "cm9rZT0iI0UwQjQ1QyIgc3Ryb2tlLW9wYWNpdHk9Ii41NSIgc3Ryb2tlLXdpZHRoPSIxLjYiLz4KICAg"
    "IDwvc3ZnPg=="
    '") repeat-x center / 40px 14px;\n'
    "}\n"
    '[data-testid="stSidebar"] {\n'
    "  background: linear-gradient(180deg, #0D1530, #141E38);\n"
    "  border-right: 1px solid rgba(224, 180, 92, .18);\n"
    "}\n"
    ".sm-owl {\n"
    "  display: block; width: 84px; height: 84px; margin: 0 auto .5rem;\n"
    '  background: url("data:image/svg+xml;base64,'
    "PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHdpZHRoPSI5NiIgaGVpZ2h0PSI5"
    "NiIgdmlld0JveD0iMCAwIDEwMCAxMDAiCiAgICAgIGZpbGw9Im5vbmUiIHN0cm9rZT0iI0UwQjQ1QyIg"
    "c3Ryb2tlLXdpZHRoPSIyLjIiIHN0cm9rZS1saW5lY2FwPSJyb3VuZCIgc3Ryb2tlLWxpbmVqb2luPSJy"
    "b3VuZCIKICAgICAgcm9sZT0iaW1nIiBhcmlhLWxhYmVsPSJPd2wgb2YgQXRoZW5hIj4KICAgICAgPHBh"
    "dGggZD0iTTI2IDMwIEwzMiAxNCBMNDIgMjYgUTUwIDIyIDU4IDI2IEw2OCAxNCBMNzQgMzAiLz4KICAg"
    "ICAgPHBhdGggZD0iTTI2IDMwIFExOCA1MiAyNiA3MiBRMzYgOTAgNTAgOTAgUTY0IDkwIDc0IDcyIFE4"
    "MiA1MiA3NCAzMCIvPgogICAgICA8Y2lyY2xlIGN4PSIzOCIgY3k9IjQyIiByPSIxMCIvPjxjaXJjbGUg"
    "Y3g9IjYyIiBjeT0iNDIiIHI9IjEwIi8+CiAgICAgIDxjaXJjbGUgY3g9IjM4IiBjeT0iNDIiIHI9IjMu"
    "NSIgZmlsbD0iI0UwQjQ1QyIvPjxjaXJjbGUgY3g9IjYyIiBjeT0iNDIiIHI9IjMuNSIgZmlsbD0iI0Uw"
    "QjQ1QyIvPgogICAgICA8cGF0aCBkPSJNNDYgNTIgTDUwIDYwIEw1NCA1MiIvPgogICAgICA8cGF0aCBk"
    "PSJNMzggNjggcTQgNCA4IDAgcTQgNCA4IDAgcTQgNCA4IDAiIG9wYWNpdHk9Ii43Ii8+CiAgICAgIDxw"
    "YXRoIGQ9Ik0zNiA3NiBxNCA0IDggMCBxNCA0IDggMCBxNCA0IDggMCBxNCA0IDggMCIgb3BhY2l0eT0i"
    "LjUiLz4KICAgICAgPHBhdGggZD0iTTQwIDkwIHY1IE02MCA5MCB2NSIvPgogICAgPC9zdmc+"
    '") center / contain no-repeat;\n'
    "}\n"
    ".sm-quote { margin: 1.25rem auto 0; max-width: 34rem; text-align: center; }\n"
    ".sm-quote blockquote {\n"
    "  margin: 0; padding: 0; border: none;\n"
    "  font-size: 1.45rem; line-height: 1.4; color: #E0B45C;\n"
    "  opacity: 1;  /* Streamlit fades blockquotes to .6: 3.9:1, below 4.5 */\n"
    "}\n"
    ".sm-quote cite { display: block; margin-top: .5rem; font-style: normal; "
    "font-size: .95rem; color: #A9B1C6; }\n"
    ".sm-divider {\n"
    "  height: 24px; margin: 1.75rem 0;\n"
    '  background: url("data:image/svg+xml;base64,'
    "PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHZpZXdCb3g9IjAgMCA0MDAgMjQi"
    "IHdpZHRoPSIxMDAlIiBoZWlnaHQ9IjI0IgogICAgICBwcmVzZXJ2ZUFzcGVjdFJhdGlvPSJ4TWlkWU1p"
    "ZCBtZWV0IiBhcmlhLWhpZGRlbj0idHJ1ZSI+CiAgICAgIDxsaW5lIHgxPSIxMCIgeTE9IjEyIiB4Mj0i"
    "MTQwIiB5Mj0iMTIiIHN0cm9rZT0iI0UwQjQ1QyIgc3Ryb2tlLW9wYWNpdHk9Ii40NSIvPgogICAgICA8"
    "bGluZSB4MT0iMjYwIiB5MT0iMTIiIHgyPSIzOTAiIHkyPSIxMiIgc3Ryb2tlPSIjRTBCNDVDIiBzdHJv"
    "a2Utb3BhY2l0eT0iLjQ1Ii8+CiAgICAgIDxlbGxpcHNlIGN4PSIwIiBjeT0iMCIgcng9IjkiIHJ5PSIz"
    "LjIiIGZpbGw9IiM4QTlBNUIiIHRyYW5zZm9ybT0idHJhbnNsYXRlKDE1MCAxNykgcm90YXRlKDMwKSIv"
    "PjxlbGxpcHNlIGN4PSIwIiBjeT0iMCIgcng9IjkiIHJ5PSIzLjIiIGZpbGw9IiM4QTlBNUIiIHRyYW5z"
    "Zm9ybT0idHJhbnNsYXRlKDE2OCA3KSByb3RhdGUoLTMwKSIvPjxlbGxpcHNlIGN4PSIwIiBjeT0iMCIg"
    "cng9IjkiIHJ5PSIzLjIiIGZpbGw9IiM4QTlBNUIiIHRyYW5zZm9ybT0idHJhbnNsYXRlKDE4NiAxNykg"
    "cm90YXRlKDMwKSIvPjxlbGxpcHNlIGN4PSIwIiBjeT0iMCIgcng9IjkiIHJ5PSIzLjIiIGZpbGw9IiM4"
    "QTlBNUIiIHRyYW5zZm9ybT0idHJhbnNsYXRlKDIxNCA3KSByb3RhdGUoLTMwKSIvPjxlbGxpcHNlIGN4"
    "PSIwIiBjeT0iMCIgcng9IjkiIHJ5PSIzLjIiIGZpbGw9IiM4QTlBNUIiIHRyYW5zZm9ybT0idHJhbnNs"
    "YXRlKDIzMiAxNykgcm90YXRlKDMwKSIvPjxlbGxpcHNlIGN4PSIwIiBjeT0iMCIgcng9IjkiIHJ5PSIz"
    "LjIiIGZpbGw9IiM4QTlBNUIiIHRyYW5zZm9ybT0idHJhbnNsYXRlKDI1MCA3KSByb3RhdGUoLTMwKSIv"
    "PgogICAgICA8Y2lyY2xlIGN4PSIyMDAiIGN5PSIxMiIgcj0iMy41IiBmaWxsPSIjRTBCNDVDIi8+CiAg"
    "ICA8L3N2Zz4="
    '") center / contain no-repeat;\n'
    "}\n"
    "@media (max-width: 640px) {\n"
    '  [data-testid="stMainBlockContainer"] { margin-top: 1rem; padding: 2.25rem '
    "1.1rem 1.5rem; }\n"
    "}\n"
    "</style>"
)

# Static HTML for ornaments only: no user or backend text ever goes in here.
OWL = '<div class="sm-owl" aria-hidden="true"></div>'
QUOTE = (
    '<div class="sm-quote"><blockquote>“The unexamined life is not worth living.”'
    "</blockquote><cite>— Socrates, in Plato's <em>Apology</em></cite></div>"
)
DIVIDER = '<div class="sm-divider" aria-hidden="true"></div>'

st.set_page_config(page_title="socratic-mind", page_icon="🏛️")
st.html(CSS)
st.markdown(OWL, unsafe_allow_html=True)
st.title("socratic-mind")
st.markdown("Examine a claim. Defend it through three questions.")
st.markdown(QUOTE, unsafe_allow_html=True)
st.markdown(DIVIDER, unsafe_allow_html=True)
st.markdown(
    "**How it works:** 1. Choose a dilemma. → 2. State your thesis. "
    "→ 3. Answer three questions."
)
st.button("Refresh", key="refresh")  # a click only reruns the script
st.markdown(DIVIDER, unsafe_allow_html=True)

MARKDOWN_ESCAPES = str.maketrans({c: "\\" + c for c in string.punctuation})


def plain(text: str) -> str:
    """Escape Markdown so user text shows exactly as typed."""
    return text.translate(MARKDOWN_ESCAPES)


def notify(message: str) -> None:
    """Keep a success message for the next run, then rerun."""
    st.session_state["notice"] = message
    st.rerun()


# The backend owns the state machine. These only turn a state into a label
# and name the one next state to ask for; the backend decides if it is allowed.
PROGRESS = {
    "TURN_1": "Turn 1 of 3",
    "TURN_2": "Turn 2 of 3",
    "TURN_3": "Turn 3 of 3",
    "COMPLETED": "Completed",
}
NEXT_STATE = {"TURN_1": "TURN_2", "TURN_2": "TURN_3", "TURN_3": "COMPLETED"}
TURNS = ["TURN_1", "TURN_2", "TURN_3"]
ROMAN = ["I", "II", "III"]


def turn_markers(state: str) -> str:
    """Markdown for the three turns, built only from the session state.

    Shape and words carry the meaning, color only repeats it: ✓ done,
    ◉ ... (now) current in terracotta, ○ still to come; all olive when completed.
    """
    if state == "COMPLETED":
        return ":green-badge[" + " · ".join(f"✓ {n}" for n in ROMAN) + " · Completed]"
    current = TURNS.index(state)
    markers = []
    for i, numeral in enumerate(ROMAN):
        if i < current:
            markers.append(f"✓ {numeral}")
        elif i == current:
            markers.append(f":primary[**◉ {numeral} (now)**]")
        else:
            markers.append(f"○ {numeral}")
    return " · ".join(markers)


def dilemma_fields(key: str, dilemma: dict | None = None) -> dict:
    """Draw the dilemma inputs; return exactly the fields the API accepts."""
    d = dilemma or {}
    return {
        "title": st.text_input(
            "Title",
            value=d.get("title", ""),
            max_chars=120,
            required=True,
            key=f"{key}-title",
        ),
        "prompt": st.text_area(
            "Prompt", value=d.get("prompt", ""), key=f"{key}-prompt"
        ),
        "category": st.text_input(
            "Category",
            value=d.get("category", ""),
            max_chars=50,
            key=f"{key}-category",
        ),
    }


if notice := st.session_state.pop("notice", None):
    st.success(notice)

# Streamlit forgets a widget's value once a run stops before drawing it (as
# st.stop() does when the backend is down). Copy the start-session thesis to a
# plain key first, so the form can start from it when it comes back.
version = st.session_state.setdefault("start_version", 0)
if f"start-{version}-thesis" in st.session_state:
    st.session_state["start_draft"] = st.session_state[f"start-{version}-thesis"]

try:
    with st.spinner("Loading dilemmas and sessions..."):
        dilemmas = api.list_dilemmas()
        sessions = api.list_sessions()
except api.BackendError as exc:
    st.error(plain(str(exc)))
    st.stop()  # nothing else on this page works without the backend
titles = {d["id"]: d["title"] for d in dilemmas}

browse, add, session_tab, start = st.tabs(
    ["Dilemmas", "Add a dilemma", "Sessions", "Start a session"]
)

with browse:
    if not dilemmas:
        st.info("No dilemmas yet. Add one in the 'Add a dilemma' tab.")
    for dilemma in dilemmas:
        did = dilemma["id"]
        label = f"{plain(dilemma['title'])} · {plain(dilemma['category'])}"
        with st.expander(label), st.form(f"dilemma-{did}"):
            changes = dilemma_fields(f"dilemma-{did}", dilemma)
            save_col, delete_col = st.columns(2)
            save = save_col.form_submit_button(
                "Save dilemma", key=f"dilemma-{did}-save", width="stretch"
            )
            delete = delete_col.form_submit_button(
                "Delete dilemma", key=f"dilemma-{did}-delete", width="stretch"
            )
            if save:
                if not changes["title"].strip():
                    st.warning("Give the dilemma a title before saving.")
                else:
                    try:
                        saved = api.update_dilemma(did, **changes)
                    except api.BackendError as exc:
                        st.error(plain(str(exc)))
                    else:
                        notify(f"Saved {plain(saved['title'])}.")
            if delete:
                try:
                    api.delete_dilemma(did)
                except api.BackendError as exc:
                    st.error(plain(str(exc)))
                else:
                    # 204 has no body, so the title comes from the list we showed.
                    notify(f"Deleted {plain(dilemma['title'])}.")

with add, st.form("add-dilemma", clear_on_submit=True):
    new_dilemma = dilemma_fields("add-dilemma")
    submitted = st.form_submit_button(
        "Add dilemma", key="add-dilemma-submit", width="stretch"
    )
    if submitted:
        if not new_dilemma["title"].strip():
            st.warning("Give the dilemma a title before saving.")
        else:
            try:
                created = api.create_dilemma(**new_dilemma)
            except api.BackendError as exc:
                st.error(plain(str(exc)))
            else:
                notify(f"Added {plain(created['title'])}.")

with session_tab:
    if not sessions:
        st.info("No sessions yet. Start one in the 'Start a session' tab.")
    for session in sessions:
        sid = session["id"]
        state = session["state"]
        progress = PROGRESS[state]
        title = titles.get(session["dilemma_id"], f"dilemma {session['dilemma_id']}")
        with st.expander(f"Session {sid} · {plain(title)} · {progress}"):
            st.markdown(turn_markers(state))
            if state == "COMPLETED":
                st.markdown(
                    ":green[You have defended your thesis through all three questions.]"
                )
            with st.form(f"session-{sid}"):
                if state == "COMPLETED":
                    st.markdown(plain(session["thesis"]))
                    save = advance = False
                    delete = st.form_submit_button(
                        "Delete session", key=f"session-{sid}-delete", width="stretch"
                    )
                else:
                    thesis = st.text_area(
                        "Thesis", value=session["thesis"], key=f"session-{sid}-thesis"
                    )
                    save_col, next_col, delete_col = st.columns(3)
                    save = save_col.form_submit_button(
                        "Save thesis", key=f"session-{sid}-save", width="stretch"
                    )
                    advance = next_col.form_submit_button(
                        "Next turn", key=f"session-{sid}-next", width="stretch"
                    )
                    delete = delete_col.form_submit_button(
                        "Delete session", key=f"session-{sid}-delete", width="stretch"
                    )
                try:
                    if save:
                        api.update_session(sid, thesis=thesis)
                        notify(f"Saved the thesis of session {sid}.")
                    if advance:
                        moved = api.update_session(sid, state=NEXT_STATE[state])
                        notify(f"Session {sid}: {PROGRESS[moved['state']]}.")
                    if delete:
                        api.delete_session(sid)
                        notify(f"Deleted session {sid}.")
                except api.BackendError as exc:
                    st.error(plain(str(exc)))

with start:
    if not dilemmas:
        st.info("Add a dilemma first.")
    else:
        with st.form("start-session"):
            # New keys after each created session give an empty form; a
            # rejected submit keeps the same keys, so the typed thesis stays.
            dilemma_id = st.selectbox(
                "Dilemma",
                options=list(titles),
                format_func=titles.get,
                key=f"start-{version}-dilemma",
            )
            thesis = st.text_area(
                "Your thesis",
                value=st.session_state.get("start_draft", ""),
                key=f"start-{version}-thesis",
            )
            if st.form_submit_button(
                "Start session", key="start-session-submit", width="stretch"
            ):
                if not thesis.strip():
                    st.warning("Write your thesis before starting.")
                else:
                    try:
                        created = api.create_session(dilemma_id, thesis)
                    except api.BackendError as exc:
                        st.error(plain(str(exc)))
                    else:
                        st.session_state["start_version"] = version + 1
                        st.session_state.pop("start_draft", None)
                        notify(f"Started session {created['id']}.")
