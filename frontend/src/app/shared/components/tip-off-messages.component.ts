import { DatePipe } from '@angular/common';
import { Component, Input } from '@angular/core';

import { TipOffMessage } from '../../core/models';

/** The conversation in a tip-off, seen by either side. */
@Component({
    selector: 'app-tip-off-messages',
    standalone: true,
    imports: [DatePipe],
    template: `
    <div class="stack">
      @for (message of messages; track $index) {
        <div class="message" [class.own]="message.from_reporter === isReporter">
          <span class="muted">{{ message.from_reporter ? (isReporter ? 'You' : 'Anonymous sender') : message.handler_name }}, {{ message.sent_on | date:'d MMM y' }}</span>
          <p class="wrap-text">{{ message.body }}</p>
        </div>
      }
    </div>
  `
})
export class TipOffMessagesComponent {
    @Input({ required: true }) messages!: TipOffMessage[];
    @Input() isReporter = false;
}
