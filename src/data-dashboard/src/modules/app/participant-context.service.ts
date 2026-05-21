import { Injectable } from '@angular/core';
import { BehaviorSubject, Observable } from 'rxjs';

export interface ParticipantOption {
  id: string;
  label: string;
}

const STORAGE_KEY = 'edc_selected_participant';

@Injectable({
  providedIn: 'root',
})
export class ParticipantContextService {
  private _participants: ParticipantOption[] = [];
  private _selected$ = new BehaviorSubject<string | null>(null);

  /** All configured participants (populated from app config). */
  get participants(): ParticipantOption[] {
    return this._participants;
  }

  /** Observable of the currently selected participant ID. */
  get selectedParticipant$(): Observable<string | null> {
    return this._selected$.asObservable();
  }

  /** Synchronous current participant ID. */
  get selectedParticipantId(): string | null {
    return this._selected$.getValue();
  }

  /**
   * Called once during app initialisation (from AppConfigService.loadConfig).
   * Restores the last selection from localStorage if it is still valid.
   */
  init(participants: ParticipantOption[]): void {
    this._participants = participants;

    const saved = localStorage.getItem(STORAGE_KEY);
    if (saved && participants.some((p) => p.id === saved)) {
      this._selected$.next(saved);
    } else if (participants.length > 0) {
      // fall back to first participant
      this._selected$.next(participants[0].id);
    }
  }

  /** Switch the active participant context. */
  selectParticipant(id: string): void {
    if (!this._participants.some((p) => p.id === id)) {
      console.warn(`ParticipantContextService: unknown participant id "${id}"`);
      return;
    }
    localStorage.setItem(STORAGE_KEY, id);
    this._selected$.next(id);
  }

  /** Returns the label for the currently selected participant, or null. */
  get selectedLabel(): string | null {
    const id = this.selectedParticipantId;
    return this._participants.find((p) => p.id === id)?.label ?? id;
  }
}
