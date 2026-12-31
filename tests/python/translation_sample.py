"""A small translation in LaTeX, made up for the tests, laid out like the real one."""
import pytest

CHAPTER = r'''% !TeX root = main.tex
\chapter{Śārīrasthāna 2}
\section{Literature} See \cite{doe-1990}.
\begin{translation}
    \item [1]
    Now the chapter on \saneng{śukra}{seed} and
    \se{śoṇita}{blood}.%
%   \item[2] this is a comment, not an item

    \item[3]  Drink \gls{vidārī} with \Gls{nimba}\sse{nimba}{neem} and \glspl{āmra}.\footnote{The reading
    \dev{pibet} “should drink”; \citep[see][38 \emph{et passim}]{doe-1990}.

    Again, \Su{3.2.3}{345} and \volcite{IA}[70]{big-book}; \cites[5]{doe-1990}{roe-2001}.}\q{check}
 \subsection{Two kinds}
 \item[4]
 \begin{itemize}
   \item One---\diff{the \enquote{first}}. \item Two \gls{unheardof}.
 \end{itemize}
 And so:
 \begin{quote} A verse.\footnote{\label{n:verse}A note.}

 More \SS\ and \wibble{odd} text, 5\% of it.\end{quote}
 \item[10.add2--3] Together, see note \ref{n:verse}, p.~\pageref{n:verse} and \ref{nowhere}.
 \item[10.add5]\q{to do}
 \item[40abc] Forty. \item[40d--41abc] Forty and more.
\end{translation}
'''
GLOSS = r'''\providecommand{\bibglsnewentry}[4]{%
 \longnewglossaryentry*{#1}{name={#3},#2}{#4}%
}
\bibglsnewentry{vidārī}%
{location={\x{}{1}},
type={plants}}%
{Indian kudzu}%
{Pueraria {tuberosa}}
\bibglsnewentry{nimba}%
{type={plants}}%
{neem}%
{}
\bibglsnewentry{āmra}%
{plural={mangoes},
type={plants}}%
{mango}%
{}
'''
BIB = r'''@Book{doe-1990,
  author = {Jane Doe and Roe, Richard},
  date   = {1990},
  title  = {A {Study}},
}
@Article{roe-2001, author = {Richard Roe}, date = {2001}, title = {More}}
@MvBook{big-book,
  author = {A. Big}, date = {1999/2002}, Shorthand = {BIG}, title = {Big Book},
}
'''


def write(folder):
    (folder / 'chapters').mkdir(parents=True)
    (folder / 'chapters' / 'translation 3-02.tex').write_text(CHAPTER, encoding='utf-8')
    (folder / 'chapters' / 'translation 3-02.aux').write_text(r'\newlabel{n:verse}{{290}{103}{Two}{x}{}}' + '\n', encoding='utf-8')
    (folder / 'book.glstex').write_text(GLOSS, encoding='utf-8')
    (folder / 'book.bib').write_text(BIB, encoding='utf-8')
    return folder


@pytest.fixture
def translated(sushruta):
    """The Suśruta project with a translation in a folder beside it."""
    return write(sushruta.parent / 'Saktumiva1' / 'translation')
