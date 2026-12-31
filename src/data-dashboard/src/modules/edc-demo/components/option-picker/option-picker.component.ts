import { Component, ElementRef, EventEmitter, Input, Output, ViewChild } from '@angular/core';
import { Option, search } from '../../models/policy-conditions';

/** Drop-down with search that takes several of the given options and nothing else. */
@Component({
  selector: 'edc-demo-option-picker',
  templateUrl: './option-picker.component.html',
  styleUrls: ['./option-picker.component.scss']
})
export class OptionPickerComponent {
  @Input({ required: true }) label = '';
  @Input({ required: true }) options: Option[] = [];
  @Input() placeholder = 'Any';
  @Input() hint = '';
  @Input() selected: string[] = [];
  @Output() selectedChange = new EventEmitter<string[]>();

  @ViewChild('input') private input!: ElementRef<HTMLInputElement>;
  text = '';

  get matching(): Option[] {
    return search(this.options.filter(o => !this.selected.includes(o.value)), this.text);
  }

  labelOf(value: string): string {
    return this.options.find(o => o.value === value)?.label ?? value;
  }

  add(value: string): void {
    this.clearText();
    this.selectedChange.emit([...this.selected, value]);
  }

  remove(value: string): void {
    this.selectedChange.emit(this.selected.filter(v => v !== value));
  }

  /** Text that was not picked from the list means nothing, so it does not stay. */
  clearText(): void {
    this.text = '';
    this.input.nativeElement.value = '';
  }

  trackByValue(_: number, option: Option): string {
    return option.value;
  }
}
