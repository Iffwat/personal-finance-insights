from abc import ABC, abstractmethod

import pandas as pd
import pdfplumber
from pdfminer.pdfdocument import PDFPasswordIncorrect


class PasswordRequiredError(Exception):
    """The PDF is encrypted and no (or a wrong) password was given."""


def _is_password_error(exc):
    seen = set()
    while exc is not None and id(exc) not in seen:
        if isinstance(exc, PDFPasswordIncorrect):
            return True
        seen.add(id(exc))
        exc = exc.__cause__ or exc.__context__
    return False


def open_pdf(pdf_path, password=None):
    """Open a PDF with pdfplumber, raising PasswordRequiredError when locked."""
    try:
        return pdfplumber.open(pdf_path, password=password or "")
    except Exception as exc:
        # pdfplumber wraps pdfminer's PDFPasswordIncorrect in its own error.
        if _is_password_error(exc):
            raise PasswordRequiredError(
                "The PDF password is incorrect." if password else
                "This PDF is password-protected. Enter its password and try again."
            ) from exc
        raise


class BaseParser(ABC):
    def __init__(self, pdf_path, password=None):
        self.pdf_path = pdf_path
        # Kept in memory only for this parse; never stored.
        self.password = password or None

    def open(self):
        return open_pdf(self.pdf_path, self.password)
        
    @abstractmethod
    def extract_transactions(self) -> pd.DataFrame:
        """
        Extracts transactions from the PDF and returns a standardized pandas DataFrame.
        Expected columns: Date, Description, Amount
        """
        pass
        
    @abstractmethod
    def extract_ending_balance(self) -> float:
        """
        Extracts the ending balance from the PDF.
        """
        pass

    def extract_opening_balance(self):
        """
        Returns the statement's opening balance, or None when unknown.
        Used to reconcile the first transaction's running balance.
        """
        return None
