import React, { useState } from 'react';
import { Sparkles, Loader2, AlertCircle } from 'lucide-react';
import { api, ApiError } from '../api/client';
import { ExpenseDraft } from '../types/api';

interface NaturalExpenseBoxProps {
  groupId: number;
  onParsed: (draft: ExpenseDraft) => void;
}

export const NaturalExpenseBox: React.FC<NaturalExpenseBoxProps> = ({ groupId, onParsed }) => {
  const [text, setText] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleParse = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!text.trim()) return;

    setIsLoading(true);
    setError(null);

    try {
      const draft = await api.expenses.parse(groupId, text.trim());
      onParsed(draft);
      setText('');
    } catch (err) {
      if (err instanceof ApiError) {
        setError(err.detail);
      } else {
        setError('Failed to parse expense description. Please try again.');
      }
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="bg-surface border border-hairline rounded-xl p-5 shadow-sm space-y-4">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <div className="p-1.5 bg-pine-light rounded-lg text-pine">
            <Sparkles className="w-4 h-4" aria-hidden="true" />
          </div>
          <div>
            <h2 className="text-base font-semibold text-slateInk-primary">Smart Natural-Language Input</h2>
            <p className="text-xs text-slateInk-secondary mt-0.5">
              Type naturally in Turkish or English (e.g. &quot;Ali 900 TL market ödedi, herkes eşit&quot;)
            </p>
          </div>
        </div>
      </div>

      {error && (
        <div
          role="alert"
          className="flex items-center gap-2 p-3 bg-crimsonDebt-light border border-crimsonDebt/30 rounded-lg text-crimsonDebt text-xs"
        >
          <AlertCircle className="w-4 h-4 shrink-0" aria-hidden="true" />
          <span>{error}</span>
        </div>
      )}

      <form onSubmit={handleParse} className="space-y-3">
        <div>
          <label htmlFor="natural-expense-input" className="sr-only">
            Describe expense in natural language
          </label>
          <textarea
            id="natural-expense-input"
            rows={2}
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder="e.g. Ahmet 450 TL taksi ödedi, Mehmet ve ben eşit bölüştük"
            className="w-full px-3 py-2.5 bg-canvas/60 border border-hairline rounded-lg text-sm text-slateInk-primary placeholder:text-slateInk-secondary/60 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-pine transition-all resize-none"
            disabled={isLoading}
          />
        </div>

        <div className="flex justify-end">
          <button
            type="submit"
            disabled={isLoading || !text.trim()}
            className="inline-flex items-center gap-2 px-4 py-2 text-sm font-medium text-white bg-pine hover:bg-pine-hover disabled:opacity-50 disabled:cursor-not-allowed rounded-lg shadow-sm transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-pine"
          >
            {isLoading ? (
              <>
                <Loader2 className="w-4 h-4 animate-spin" aria-hidden="true" />
                <span>Parsing Draft...</span>
              </>
            ) : (
              <>
                <Sparkles className="w-4 h-4" aria-hidden="true" />
                <span>Parse & Review Draft</span>
              </>
            )}
          </button>
        </div>
      </form>
    </div>
  );
};
